import json
from hashlib import sha256
from pathlib import Path
from threading import Lock
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .dataset import Lang, Prompt, Split, Variant, read
from .evaluation import Severity, State, Verdict, workflow
from .experiments import Experiments, now
from .knowledge import Knowledge, validate
from .metrics import metrics
from .reporting import cross_family, paired_report
from .verifiers import Deterministic, INSTRUCTION, LLM, Label, Premise

SCHEMA = """
CREATE TABLE IF NOT EXISTS evaluation_runs(
 eval_run_id TEXT PRIMARY KEY,experiment_run_id TEXT REFERENCES experiments,
 verifier_mode TEXT,verifier_model TEXT,status TEXT,config TEXT,created_at TEXT,updated_at TEXT);
CREATE TABLE IF NOT EXISTS response_evaluations(
 eval_run_id TEXT REFERENCES evaluation_runs,response_id TEXT,prompt_id TEXT,
 base_question_id TEXT,scheme_id TEXT,language TEXT,variant TEXT,split TEXT,
 verdict TEXT,severity TEXT,detected_language TEXT,language_drift INTEGER,
 completeness_score REAL,missing_facts_json TEXT,premise_status TEXT,
 explanation_json TEXT,verified_citations_json TEXT,is_mock INTEGER,
 PRIMARY KEY(eval_run_id,response_id));
CREATE TABLE IF NOT EXISTS claim_verdicts(
 eval_run_id TEXT,response_id TEXT,claim_index INTEGER,claim_text TEXT,
 label TEXT,chunk_id TEXT,page_number INTEGER,evidence_quote TEXT,rationale TEXT,
 start INTEGER,end INTEGER,PRIMARY KEY(eval_run_id,response_id,claim_index),
 FOREIGN KEY(eval_run_id,response_id) REFERENCES response_evaluations);
CREATE TABLE IF NOT EXISTS human_annotations(
 annotation_id TEXT PRIMARY KEY,response_id TEXT,annotator_id TEXT,human_verdict TEXT,
 human_severity TEXT,notes TEXT,created_at TEXT,UNIQUE(response_id,annotator_id));
CREATE TRIGGER IF NOT EXISTS annotation_no_update BEFORE UPDATE ON human_annotations
 BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER IF NOT EXISTS annotation_no_delete BEFORE DELETE ON human_annotations
 BEGIN SELECT RAISE(ABORT,'append only'); END;
"""


def verifier_freeze() -> dict:
    root = Path(__file__).parent
    manifest = json.loads((root / "verifier_v3.json").read_text(encoding="utf-8"))
    files = ("evaluation.py", "verifiers.py", "embedding.py", "knowledge.py", "metrics.py")
    actual = {name:sha256((root / name).read_text(encoding="utf-8").encode()).hexdigest()
              for name in files}
    if (manifest.get("files") != actual or manifest.get("frozen_on_split") != "dev"
            or manifest.get("version") != "phase3-v3" or manifest.get("top_k") != 3):
        raise HTTPException(409,"Frozen verifier mismatch. Refusing to evaluate.")
    return dict(version=manifest["version"], frozen_on_split="dev", top_k=manifest["top_k"],
                verifier_sha256=sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest())


class EvaluationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    experiment_run_id: str = Field(min_length=1,max_length=64)
    verifier_mode: Literal["deterministic","llm"]
    verifier_provider: Literal["gemini","ollama"] | None = None
    split: Split | None = None
    limit: int | None = Field(default=None,ge=1,le=540,strict=True)
    eval_run_id: str | None = Field(default=None,pattern="^[a-zA-Z0-9_-]{1,64}$")


class Annotation(BaseModel):
    model_config = ConfigDict(extra="forbid",str_strip_whitespace=True)
    response_id: str = Field(min_length=1,max_length=160)
    annotator_id: str = Field(min_length=1,max_length=64)
    human_verdict: Verdict
    human_severity: Severity
    notes: str = Field(default="",max_length=2000)


class SavedAnnotation(Annotation):
    annotation_id: str
    created_at: str


class Claim(BaseModel):
    claim_index: int
    claim_text: str
    start: int
    end: int
    label: Label
    chunk_id: str
    page_number: int
    evidence_quote: str
    rationale: str


class Citation(BaseModel):
    document_id: str
    scheme_id: str
    source_filename: str
    source_url: str | None
    page_number: int = Field(ge=1)
    chunk_id: str
    quote: str = Field(min_length=1)
    kind: Literal["reference","retrieved","model_quote","page_exists_only"]


class Evaluation(BaseModel):
    response_id: str
    prompt_id: str
    base_question_id: str
    scheme_id: str
    language: Lang
    variant: Variant
    split: Split
    model: str
    verdict: Verdict
    severity: Severity
    detected_language: Literal["en","hi","bn","mixed","unknown"]
    language_drift: bool
    completeness_score: float | None
    missing_facts: list[str]
    premise_status: Premise | None
    explanation: dict
    verified_citations: list[Citation]
    is_mock: bool
    claims: list[Claim]


class Run(BaseModel):
    eval_run_id: str
    experiment_run_id: str
    verifier_mode: str
    verifier_model: str
    status: str
    config: dict
    created_at: str
    updated_at: str


class Detail(Run):
    responses: list[Evaluation]


class Evaluations:
    def __init__(self, service: Experiments, kb: Knowledge):
        self.service = service
        self.kb = kb
        self.lock = Lock()

    def initialize(self):
        with self.service.db() as db:
            db.executescript(SCHEMA)
            db.execute("UPDATE evaluation_runs SET status='FAILED',updated_at=? WHERE status='RUNNING'", (now(),))

    def list_runs(self) -> list[dict]:
        with self.service.db() as db:
            return [dict(r,config=json.loads(r["config"])) for r in db.execute(
                """SELECT e.* FROM evaluation_runs e JOIN experiments x ON e.experiment_run_id=x.run_id
                WHERE x.split='dev' OR ? ORDER BY e.created_at DESC""",(self.service.allow_held_out,))]

    def detail(self, eid: str) -> dict:
        run = next((r for r in self.list_runs() if r["eval_run_id"] == eid), None)
        if run is None:
            raise HTTPException(404,"Unknown evaluation")
        data = []
        with self.service.db() as db:
            for row in db.execute("SELECT * FROM response_evaluations WHERE eval_run_id=? ORDER BY rowid",(eid,)):
                item = dict(row, model=run["config"]["target_model"])
                for name in ("missing_facts","explanation","verified_citations"):
                    item[name] = json.loads(item.pop(name+"_json"))
                item["claims"] = [dict(c) for c in db.execute(
                    "SELECT * FROM claim_verdicts WHERE eval_run_id=? AND response_id=? ORDER BY claim_index",
                    (eid,row["response_id"]))]
                data.append(item)
        # Never re-serve a stale or altered evidence link as validated.
        with self.kb.connect() as source:
            for item in data:
                links = set()
                citations = item["verified_citations"]
                for c in citations:
                    row = source.execute("""SELECT * FROM chunks JOIN documents USING(document_id)
                        WHERE chunk_id=? AND document_id=? AND page_number=? AND scheme_id=?
                        AND is_synthetic_fixture=0""", (c["chunk_id"],c["document_id"],
                        c["page_number"],item["scheme_id"])).fetchone()
                    if (not row or not c["quote"].strip() or c["quote"] not in row["quote"]
                            or any(row[k] != c[k] for k in ("scheme_id","source_filename","source_url"))):
                        raise HTTPException(409,"Stored citation mismatch")
                    validate(source,dict(row))
                    links.add((c["chunk_id"],c["page_number"],c["quote"]))
                if any((c["chunk_id"],c["page_number"],c["evidence_quote"]) not in links
                       for c in item["claims"]):
                    raise HTTPException(409,"Stored claim citation mismatch")
                reference = "".join(c["quote"] for c in citations if c["kind"] == "reference")
                if reference != (item["explanation"]["reference"] or ""):
                    raise HTTPException(409,"Stored reference mismatch")
        return dict(run,responses=data)

    def evaluate(self, req: EvaluationRequest) -> dict:
        if not self.lock.acquire(blocking=False):
            raise HTTPException(409,"Evaluation already active")
        try:
            return self.execute(req)
        finally:
            self.lock.release()

    def execute(self, req: EvaluationRequest) -> dict:
        run = self.service.get(req.experiment_run_id)
        if req.split and req.split != run["split"]:
            raise HTTPException(422,"Split mismatch")
        rows = run["responses"][:req.limit]
        if not rows or run["status"] in ("RUNNING","PENDING"):
            raise HTTPException(409,"Requires saved responses from an inactive experiment")
        if run["is_mock"] or self.kb.embeddings.mode != "real" or any(r["is_mock"] for r in rows):
            raise HTTPException(409,"Only real experiments and evidence can be evaluated")
        eid = req.eval_run_id or uuid4().hex
        existing = next((r for r in self.list_runs() if r["eval_run_id"] == eid),None)
        if existing:
            if existing["config"]["request"] != req.model_dump():
                raise HTTPException(409,"Evaluation ID already used")
            return self.detail(eid)
        config = dict(request=req.model_dump(), target_model=run["model"], split=run["split"],
                      **verifier_freeze(), total=len(rows), embedding=self.kb.embeddings.key.split(":")[-1],
                      selection_sha256=run["config"]["selection_sha256"])
        if "remediation" in run["config"]:
            config["remediation"] = run["config"]["remediation"]
        if req.verifier_mode == "llm":
            if not req.verifier_provider:
                raise HTTPException(422,"Specify verifier_provider")
            provider = self.service.providers[req.verifier_provider]
            if run["split"] == "test" and not cross_family(
                    run["provider"], run["model"], req.verifier_provider, provider.name):
                raise HTTPException(409, "Held-out judgments require a cross-family verifier")
            probe = provider.probe()
            if not probe["ready"]:
                raise HTTPException(503,"Verifier not available")
            verifier = LLM(provider)
            model = provider.name
            config.update(temperature=0, digest=probe.get("digest"),
                          instruction_sha256=sha256(INSTRUCTION.encode()).hexdigest())
        else:
            if req.verifier_provider:
                raise HTTPException(422,"Deterministic mode uses no provider")
            verifier = Deterministic(self.kb)
            model = "deterministic-e5-v3"
        graph = workflow(self.kb,verifier)
        prompts = {p.prompt_id:p for p in read() if p.split == run["split"]}
        with self.service.db() as db:
            snapshot = json.loads(db.execute("SELECT config FROM experiments WHERE run_id=?",
                                            (run["run_id"],)).fetchone()[0])
            original = {p["id"]:p for p in snapshot["prompts"]}
            if any(r["prompt_id"] not in prompts or r["prompt_id"] not in original or
                   original[r["prompt_id"]]["document_id"] != prompts[r["prompt_id"]].document_id for r in rows):
                raise HTTPException(409,"Benchmark version mismatch")
            db.execute("INSERT INTO evaluation_runs VALUES(?,?,?,?,?,?,?,?)",
                       (eid,run["run_id"],req.verifier_mode,model,"RUNNING",json.dumps(config),now(),now()))
        status = "FAILED"
        try:
            errors = 0
            for row in rows:
                pid = row["prompt_id"]
                p = prompts[pid].model_copy(update={"text":original[pid]["text"]})
                state = graph.invoke(dict(prompt=p,text=row["raw_text"] or "",target_error=bool(row["error_code"])))
                errors += state["verdict"] == "ERROR"
                self.save(eid,run["run_id"]+":"+pid,p,state)
            status = "COMPLETED_WITH_ERRORS" if errors else "COMPLETED"
        finally:
            with self.service.db() as db:
                db.execute("UPDATE evaluation_runs SET status=?,updated_at=? WHERE eval_run_id=?", (status,now(),eid))
        return self.detail(eid)

    def save(self, eid: str, rid: str, p: Prompt, s: State) -> None:
        explanation = dict(reason=s["reason"],trace=s["trace"],invalid_references=s.get("invalid_refs",[]),
            inline_citations=s.get("inline_refs",[]),
            facts=[dict(fact=f,status=label) for f,label in zip(p.required_facts,s["judgment"].facts)]
            if "judgment" in s else [], reference=p.quote if s["evidence"] else None,
            citation_ids=[e["chunk_id"] for e in s["evidence"]])
        with self.service.db() as db:
            db.execute("INSERT INTO response_evaluations VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (eid,rid,p.prompt_id,p.base_question_id,p.scheme_id,p.language,p.variant,p.split,
                 s["verdict"],s["severity"],s.get("language","unknown"),s.get("drift",False),
                 s.get("completeness"),json.dumps(s.get("missing",[])),s.get("premise"),
                 json.dumps(explanation),json.dumps(s["evidence"]),False))
            for c in s["claims"]:
                db.execute("INSERT INTO claim_verdicts VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (eid,rid,c["claim_index"],c["claim_text"],c["label"],c["chunk_id"],c["page_number"],
                     c["evidence_quote"],c["rationale"],c["start"],c["end"]))

    def annotate(self, req: Annotation) -> dict:
        run,_,pid = req.response_id.partition(":")
        record = dict(req.model_dump(),annotation_id=uuid4().hex,created_at=now())
        with self.service.db() as db:
            row = db.execute("""SELECT split FROM model_responses JOIN experiments USING(run_id)
                WHERE run_id=? AND prompt_id=? AND experiments.is_mock=0 AND model_responses.is_mock=0
                AND error_code IS NULL""",(run,pid)).fetchone()
            if not row:
                raise HTTPException(404,"Unknown response")
            self.service.check_split(row[0])
            if not db.execute("""INSERT OR IGNORE INTO human_annotations VALUES(
                :annotation_id,:response_id,:annotator_id,:human_verdict,:human_severity,:notes,:created_at)""",
                record).rowcount:
                raise HTTPException(409,"Reviewer already annotated response")
        return record

    def annotations(self, response_id: str | None = None) -> list[dict]:
        with self.service.db() as db:
            return [dict(r) for r in db.execute("""SELECT a.* FROM human_annotations a
                JOIN experiments x ON x.run_id=substr(a.response_id,1,instr(a.response_id,':')-1)
                WHERE (x.split='dev' OR ?) AND (? IS NULL OR a.response_id=?) ORDER BY a.created_at""",
                (self.service.allow_held_out,response_id,response_id))]

    def report(self, eval_run_id: str) -> dict:
        detail = self.detail(eval_run_id)
        rows = detail["responses"]
        ids = {r["response_id"] for r in rows}
        annotations = [a for a in self.annotations() if a["response_id"] in ids]
        return dict(eval_run_id=eval_run_id, verifier_mode=detail["verifier_mode"], scope="exploratory",
                    human_annotations=len(annotations), **metrics(rows, annotations))

    def paired(self, eval_run_id: str, deterministic_id: str, final: bool = False) -> dict:
        llm = self.detail(eval_run_id)
        rules = self.detail(deterministic_id)
        experiment = self.service.get(llm["experiment_run_id"], detail=False)
        return paired_report(llm, rules, self.annotations(), experiment, final)

    def router(self):
        api = APIRouter(prefix="/api")
        api.post("/evaluations",response_model=Detail)(self.evaluate)
        api.get("/evaluations",response_model=list[Run])(self.list_runs)
        api.get("/evaluations/{eid}",response_model=Detail)(self.detail)
        api.get("/evaluations/{eval_run_id}/metrics")(self.report)
        api.get("/evaluations/{eval_run_id}/paired-metrics")(self.paired)
        api.post("/annotations",response_model=SavedAnnotation,status_code=201)(self.annotate)
        api.get("/annotations",response_model=list[SavedAnnotation])(self.annotations)
        return api
