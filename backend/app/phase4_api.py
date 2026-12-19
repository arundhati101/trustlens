import csv
import io
import json
from collections import defaultdict
from typing import Iterator, Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from .metrics import LANGUAGES, agreement, metrics
from .remediation import Remediations, paired


class Comparison(BaseModel):
    baseline_eval_id: str
    remediated_eval_id: str
    remediation: dict
    scope: str
    pairs: list[dict]
    overall: dict
    by: dict


class Validation(BaseModel):
    eval_run_id: str
    human_annotations_count: int
    progress: int
    target: int
    per_language: dict[str,int]
    target_per_language: int
    precision: dict
    recall: dict
    f1: dict
    confusion_matrix: dict[str,int]
    disagreements: list[dict]


def validation(rows: list[dict], annotations: list[dict]) -> dict:
    lookup = {r["response_id"]:r for r in rows}
    votes = defaultdict(set)
    disagreements = []
    binary = {"PASS","FAIL"}
    for a in annotations:
        rid = a["response_id"]
        r = lookup[rid]
        verdict = a["human_verdict"]
        votes[rid].add(verdict)
        if verdict != r["verdict"]:
            disagreements.append(dict(response_id=rid, prompt_id=r["prompt_id"], automated=r["verdict"],
                                      human=verdict, annotator_id=a["annotator_id"]))
    counts = dict.fromkeys(LANGUAGES,0)
    for rid, labels in votes.items():
        if len(labels)==1 and labels <= binary and lookup[rid]["verdict"] in binary:
            counts[lookup[rid]["language"]] += 1
    return dict(human_annotations_count=len(annotations), progress=sum(min(n,50) for n in counts.values()),
                target=150, per_language=counts, target_per_language=50, disagreements=disagreements,
                **agreement(rows,annotations))


def safe_cell(value: object) -> object:
    if isinstance(value,(list,dict)):
        return json.dumps(value,ensure_ascii=False)
    if isinstance(value,str) and (value.startswith(("\t","\r","\n")) or
                                  value.lstrip().startswith(("=","+","-","@"))):
        return "'" + value
    return value


def csv_rows(meta: dict, rows: list[dict]) -> Iterator[str]:
    buffer = io.StringIO(newline="")
    fields = [*meta,*rows[0]] if rows else list(meta)
    writer = csv.DictWriter(buffer,fieldnames=fields)
    writer.writeheader()
    yield "\ufeff" + buffer.getvalue()
    for row in rows:
        buffer.seek(0)
        buffer.truncate()
        writer.writerow({k:safe_cell(v) for k,v in {**meta,**row}.items()})
        yield buffer.getvalue()


def phase4(rem: Remediations) -> APIRouter:
    api = APIRouter(prefix="/api")
    api.get("/remediations")(rem.configs)
    api.post("/remediations")(rem.save)
    api.post("/remediations/{remediation_id}/run",status_code=202)(rem.launch)
    ev, service = rem.ev, rem.service

    @api.get("/remediations/jobs")
    def jobs() -> list[dict]:
        with service.db() as db:
            return [dict(r) for r in db.execute("""SELECT j.*,
                CASE WHEN j.status='GENERATING' AND x.status!='COMPLETED' THEN x.status
                ELSE j.status END AS phase FROM remediation_jobs j JOIN experiments x
                ON x.run_id=j.experiment_run_id WHERE x.split='dev' OR ? ORDER BY x.created_at DESC""",
                (service.allow_held_out,))]

    @api.get("/remediations/compare")
    def compare(baseline_eval_id: str, remediated_eval_id: str) -> Comparison:
        a,b = ev.detail(baseline_eval_id),ev.detail(remediated_eval_id)
        x,y = (service.get(r["experiment_run_id"],False) for r in (a,b))
        recipe = y["config"].get("remediation")
        if ("remediation" in x["config"] or not recipe or recipe != b["config"].get("remediation")
                or any(r["config"]["target_model"] != exp["model"] or
                       any(bool(t["is_mock"]) != exp["is_mock"] for t in r["responses"])
                       for r, exp in ((a,x),(b,y)))
                or x["provider"] != y["provider"] or x["config"]["digest"] != y["config"]["digest"]
                or x["is_mock"] != y["is_mock"] or not any(c.model_dump()==recipe for c in rem.configs())):
            raise HTTPException(409,"Choose a matching baseline and frozen remediation")
        return Comparison(baseline_eval_id=baseline_eval_id,remediated_eval_id=remediated_eval_id,
                          remediation=recipe,**paired(a,b,ev.annotations()))

    def labels(rows: list[dict]) -> list[dict]:
        ids = {r["response_id"] for r in rows}
        return [a for a in ev.annotations() if a["response_id"] in ids]

    def summary_from_rows(eid: str, rows: list[dict], annotations: list[dict]) -> Validation:
        return Validation(eval_run_id=eid,**validation(rows,annotations))

    @api.get("/validation/summary")
    def summary(eval_run_id: str) -> Validation:
        rows = ev.detail(eval_run_id)["responses"]
        return summary_from_rows(eval_run_id,rows,labels(rows))

    @api.get("/evaluations/{eval_run_id}/cases")
    def cases(eval_run_id: str) -> dict:
        detail = ev.detail(eval_run_id)
        exp = service.get(detail["experiment_run_id"])
        with service.db() as db:
            snapshot = json.loads(db.execute("SELECT config FROM experiments WHERE run_id=?",
                                             (exp["run_id"],)).fetchone()[0])
        prompts = {p["id"]:p["text"] for p in snapshot["prompts"]}
        raw = {r["prompt_id"]:r for r in exp["responses"]}
        for r in detail["responses"]:
            pid = r["prompt_id"]
            if bool(r["is_mock"]) != exp["is_mock"] or raw[pid]["is_mock"] != exp["is_mock"]:
                raise HTTPException(409,"Inconsistent provenance")
            r.update(question=prompts[pid],raw_text=raw[pid]["raw_text"],error_code=raw[pid]["error_code"],
                     is_mock=bool(r["is_mock"]),language_drift=bool(r["language_drift"]))
        return dict(detail,is_mock=exp["is_mock"],provider=exp["provider"])

    @api.get("/exports/{eval_run_id}")
    def export(eval_run_id: str, format: Literal["json","csv"]="json") -> StreamingResponse:
        data = cases(eval_run_id)
        rows = data.pop("responses")
        annotations = labels(rows)
        data.update(scope="exploratory",human_annotations_count=len(annotations))
        headers = {"Content-Disposition": f'attachment; filename="trustlens-{eval_run_id}.{format}"',
                   **{k:str(data[k]) for k in ("eval_run_id","verifier_mode","is_mock","human_annotations_count")}}
        if format == "csv":
            # Per-row flags and evaluation IDs are already in the evaluation table.
            meta = {k:v for k,v in data.items() if not rows or k not in rows[0]}
            return StreamingResponse(csv_rows(meta,rows),media_type="text/csv",headers=headers)
        def payload() -> Iterator[str]:
            # Batch JSON by response, avoiding a thread-pool dispatch per token.
            metadata = dict(data, metrics=metrics(rows,annotations),
                            validation=summary_from_rows(eval_run_id,rows,annotations).model_dump())
            yield json.dumps(metadata,ensure_ascii=False,allow_nan=False)[:-1] + ',"responses":['
            for i, row in enumerate(rows):
                yield ("," if i else "") + json.dumps(row,ensure_ascii=False,allow_nan=False)
            yield "]}"

        return StreamingResponse(payload(),media_type="application/json",headers=headers)

    return api
