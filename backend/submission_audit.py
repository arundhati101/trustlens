"""Read-only audit of the frozen development pilot using the running loopback API."""
import csv
import hashlib
import io
import json
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

import httpx

from .app.eval_api import verifier_freeze
from .app.metrics import metrics
from .app.remediation import Recipe, freeze
from .app.sources import ROOT, SCHEMES

ART = ROOT / "artifacts"
V3 = "e605b4dda866f2cd5eb8fb5a0dc90a0a2ce8c3d742017465ab0224e945da8722"
REM = "46512e90e333bd6f179223d6ae2186820a3229c5ad63109f6fa3d1022ef1ce23"
WEIGHT = "1a55775f53449dac10a2bcbc312469fac40b96d53198c407081a831f81c98477"
IDS = ("v3-baseline-pre04", "v3-rem-pre04", "phase3-v2-deterministic", "phase3-v2-llm",
       "rem-f682c7c6dfe8437cba50268b1751d7f6")


def check(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def connect(name: str) -> sqlite3.Connection:
    db = sqlite3.connect((ART / name).as_uri()+"?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    db.execute("BEGIN")
    return db


def integrity(db: sqlite3.Connection) -> dict:
    check(verifier_freeze()["verifier_sha256"] == V3, "Verifier freeze mismatch")
    print("PASS verifier-v3 (5 files, canonical manifest)", V3)
    saved = json.loads(db.execute("SELECT snapshot FROM remediation_configs WHERE remediation_id=?",
                                  ("rem-dev-v1",)).fetchone()[0])
    index = digest(ART/"fixtures.real.faiss")
    expected = freeze(Recipe(remediation_id="rem-dev-v1"),index).model_dump()
    expected["frozen_at"] = "2026-12-19T15:15:36.121569+00:00"
    check(saved==expected and saved["config_sha256"]==REM, "Remediation freeze mismatch")
    print("PASS rem-dev-v1",REM)
    with closing(connect("fixtures.real.sqlite3")) as source:
        check(source.execute("SELECT checksum FROM manifest").fetchone()[0]==index,"Index mismatch")
        check(source.execute("SELECT count(*) FROM chunks").fetchone()[0]==243,"Chunk count")
        print("PASS FAISS",index)
        for scheme in SCHEMES:
            pdf = ROOT/"data/documents"/scheme.source_filename
            meta = json.loads(pdf.with_suffix(".json").read_text(encoding="utf-8"))
            doc = source.execute("SELECT * FROM documents WHERE scheme_id=?",(scheme.scheme_id,)).fetchone()
            sha = digest(pdf)
            check(sha==meta["sha256"]==doc["sha256"] and not doc["is_synthetic_fixture"]
                  and doc["source_url"]==meta["source_url"]==scheme.source_url
                  and doc["document_id"]==scheme.scheme_id+"-"+sha, pdf.name)
            print("PASS",pdf.name,sha)
    check(digest(ART/"e5/model.safetensors")==WEIGHT,"E5 weights mismatch")
    print("PASS multilingual-e5-small model.safetensors",WEIGHT)
    return saved


def cell(value: object) -> str:
    if isinstance(value,(list,dict)):
        return json.dumps(value,ensure_ascii=False)
    if value is None:
        return ""
    text = str(value)
    if isinstance(value,str) and (text.startswith(("\t","\r","\n")) or text.lstrip()[:1] in ("=","+","-","@")):
        return "'"+text
    return text


def reconcile(db: sqlite3.Connection, api: httpx.Client, eid: str, recipe: dict) -> list[dict]:
    meta = dict(db.execute("""SELECT e.* FROM evaluation_runs e JOIN experiments x
        ON x.run_id=e.experiment_run_id WHERE e.eval_run_id=? AND x.split='dev'
        AND x.is_mock=0 AND x.status='COMPLETED' AND e.status='COMPLETED'""",(eid,)).fetchone())
    meta["config"] = json.loads(meta["config"])
    rid = meta["experiment_run_id"]
    exp = db.execute("SELECT * FROM experiments WHERE run_id=?",(rid,)).fetchone()
    snapshot = json.loads(exp["config"])
    if eid.startswith("v3-"):
        check(meta["config"]["verifier_sha256"]==V3,eid+" verifier")
    if eid in (IDS[1],IDS[4]):
        check(snapshot["remediation"]==meta["config"]["remediation"]==recipe,eid+" remediation")
    questions = {p["id"]:p["text"] for p in snapshot["prompts"]}
    meta.update(is_mock=False,provider=exp["provider"],scope="exploratory",human_annotations_count=0)
    rows = []
    for row in db.execute("""SELECT v.*,m.raw_text,m.error_code FROM response_evaluations v
            JOIN model_responses m ON m.run_id=? AND m.prompt_id=v.prompt_id
            WHERE v.eval_run_id=? AND v.split='dev' AND v.base_question_id='pre-04'
            AND v.is_mock=0 AND m.is_mock=0 ORDER BY v.rowid""",(rid,eid)):
        item = dict(row,model=exp["model"],is_mock=False,language_drift=bool(row["language_drift"]),
                    question=questions[row["prompt_id"]])
        for key in ("explanation","missing_facts","verified_citations"):
            item[key] = json.loads(item.pop(key+"_json"))
        item["claims"] = [dict(c) for c in db.execute("""SELECT * FROM claim_verdicts
            WHERE eval_run_id=? AND response_id=? ORDER BY claim_index""",(eid,row["response_id"]))]
        rows.append(item)
    check(len(rows)==len({r["prompt_id"] for r in rows})==9,eid+" selection")
    dashboard = api.get(f"evaluations/{eid}/metrics").raise_for_status().json()
    expected = metrics(rows,[])
    check(dashboard==dict(eval_run_id=eid,verifier_mode=meta["verifier_mode"],scope="exploratory",
                          human_annotations=0,**expected),eid+" dashboard rates or breakdowns")
    check(api.get(f"evaluations/{eid}/cases").raise_for_status().json()["responses"]==rows,eid+" cases")
    for fmt in ("json","csv"):
        response = api.get(f"exports/{eid}",params={"format":fmt}).raise_for_status()
        for name in ("eval_run_id","verifier_mode","is_mock","human_annotations_count"):
            check(response.headers[name]==str(meta[name]),eid+" header "+name)
        if fmt=="json":
            data = response.json()
            validation = data.pop("validation")
            check(validation==api.get("validation/summary",params={"eval_run_id":eid}).raise_for_status().json()
                  and validation["progress"]==0 and all(validation[k]["value"] is None
                  for k in ("precision","recall","f1")),eid+" calibration")
            check(data==dict(meta,responses=rows,metrics=expected),eid+" JSON")
        else:
            check(response.content.startswith(b"\xef\xbb\xbf"),eid+" BOM")
            records = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"),newline="")))
            check(records==[{k:cell(v) for k,v in (meta|r).items()} for r in rows],eid+" CSV")
    # Cross-check headline numbers independently of the shared metrics implementation.
    counts = Counter(r["verdict"] for r in rows)
    labels = Counter(c["label"] for r in rows for c in r["claims"])
    m = dashboard["overall"]
    check(m["verdict_counts"]==counts and m["evaluable"]==counts["PASS"]+counts["FAIL"]
          and m["answer_success_rate"]["numerator"]==counts["PASS"]
          and m["unsupported_claim_rate"]["numerator"]==labels["UNSUPPORTED"]
          and m["unsupported_claim_rate"]["denominator"]==labels.total(),eid+" direct counts")
    print(f"PASS {eid} SQLite=dashboard=JSON=CSV rows=9 pass={counts['PASS']}/{m['evaluable']} "
          f"drift={sum(r['language_drift'] for r in rows)}/9 supported={labels['SUPPORTED']}/{labels.total()} "
          f"unsupported={labels['UNSUPPORTED']}/{labels.total()}")
    return rows


def main() -> None:
    with closing(connect("fixtures.experiments.sqlite3")) as db:
        recipe = integrity(db)
        check(db.execute("SELECT count(*) FROM human_annotations").fetchone()[0]==0,
              "Pilot snapshot changed. Review annotations before reporting.")
        with httpx.Client(base_url="http://127.0.0.1:8000/api/",trust_env=False,timeout=60) as api:
            check(api.get("health").raise_for_status().json()["vectors"]==243,"Wrong server")
            runs = [reconcile(db,api,eid,recipe) for eid in IDS]
            report = api.get("remediations/compare",params=dict(
                baseline_eval_id=IDS[0],remediated_eval_id=IDS[1])).raise_for_status().json()
            left,right = ({r["prompt_id"]:r["verdict"] for r in rows} for rows in runs[:2])
            pairs = {p["prompt_id"]:(p["before"],p["after"]) for p in report["pairs"]}
            check(left.keys()==right.keys() and pairs=={k:(left[k],right[k]) for k in left},"Pair mismatch")
            check(report["overall"]["counts"]==dict(fixed=4,regressed=0,unchanged_fail=4,
                  unchanged_pass=0,indeterminate_or_error=1),"Paired totals")
            print("PASS v3 pairs=9 fixed=4 regressed=0 unchanged_fail=4 indeterminate=1")
            print("PASS annotations=0/150 precision=null recall=null F1=null")


if __name__=="__main__":
    main()
