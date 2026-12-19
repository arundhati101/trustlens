"""Read-only QA on the local dev pilot. No provider calls or annotations."""
import csv
import io
import sqlite3
from hashlib import sha256
from pathlib import Path

import httpx

BASE = "phase3-v2-deterministic"
PILOT = "0aa6766b125f4c63b2197d518a70b077"
PRIOR = {
    "experiments":"9e97f42d2a3476ef740d036bbc9e82099329c62c816935d062761b9a7cc9b9bf",
    "model_responses":"cdf8fc62d527e2ff68bb0c8f8fa37287e09dd8970adb7f552c2be376940070a6",
    "evaluation_runs":"5130daaaa620a6fcc5c2b31a36d13f974fc3cb021d461114ac3fca86b4e91c94",
    "response_evaluations":"692429a990587e30a69d3c0e6c3e9f457a1e31d5cb5396f5849e348558a805c8",
    "claim_verdicts":"b2aad3cc44ac3ad2813d815930691711ee97f4424b5f9d424c458bca29da9ad5",
}


def check() -> None:
    db = sqlite3.connect(Path("artifacts/fixtures.experiments.sqlite3").resolve().as_uri()+"?mode=ro", uri=True)
    for table, expected in PRIOR.items():
        where = ("run_id=?" if table in ("experiments","model_responses") else
                 """eval_run_id IN (SELECT eval_run_id FROM evaluation_runs WHERE experiment_run_id=?
                    AND eval_run_id IN ('pilot3-deterministic','pilot3-llm','phase3-v2-deterministic','phase3-v2-llm'))""")
        rows = db.execute(f"SELECT * FROM {table} WHERE {where} ORDER BY rowid",(PILOT,)).fetchall()
        assert sha256(str(rows).encode()).hexdigest()==expected,table
        print("Unchanged",table,len(rows))
    eid = db.execute("""SELECT j.eval_run_id FROM remediation_jobs j JOIN experiments e
        ON e.run_id=j.experiment_run_id WHERE j.remediation_id='rem-dev-v1' AND e.split='dev'
        ORDER BY e.created_at LIMIT 1""").fetchone()[0]
    db.close()
    with httpx.Client(base_url="http://127.0.0.1:8000/api/",timeout=60,trust_env=False) as api:
        comparison = api.get("remediations/compare",params=dict(
            baseline_eval_id=BASE,remediated_eval_id=eid)).raise_for_status().json()
        assert len(comparison["pairs"])==9
        print("Evaluation",eid,comparison["overall"]["counts"])
        for p in comparison["pairs"]:
            assert p["prompt_id"].startswith("pre-04:")
            print(p["prompt_id"],p["before"],"->",p["after"])
        result = comparison["overall"]
        for key, val in result["delta"].items():
            if "value" in val:
                print(key, *[result[k][key]["value"] for k in ("baseline","remediated","delta")])
        print("Calibration",api.get("validation/summary",params={"eval_run_id":eid}).raise_for_status().json())
        for run in (BASE,eid):
            data = api.get("exports/"+run).raise_for_status().json()
            assert data["is_mock"] is False and data["verifier_mode"]=="deterministic"
            raw = api.get("exports/"+run+"?format=csv").raise_for_status().content
            assert raw.startswith(b"\xef\xbb\xbf")
            records = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
            assert len(records)==len(data["responses"])==9
            assert [r["question"] for r in records]==[r["question"] for r in data["responses"]]
            print(run,"drift", [r["prompt_id"] for r in records if r["language_drift"]=="True"])
            print("Exports JSON and CSV verified",len(raw),"bytes")


if __name__ == "__main__":
    check()
