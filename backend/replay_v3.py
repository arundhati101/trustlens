"""Re-score only the two stored pre-04 dev arms without invoking a generator."""
from hashlib import sha256

from .app.eval_api import EvaluationRequest, verifier_freeze
from .app.main import app
from .app.remediation import paired

ARMS = (
    ("0aa6766b125f4c63b2197d518a70b077","phase3-v2-deterministic","v3-baseline-pre04"),
    ("1f6ccbd70fa7459fa777c715fa68f7c5","rem-f682c7c6dfe8437cba50268b1751d7f6","v3-rem-pre04"),
)


def original_hashes(service) -> dict:
    hashes = {}
    with service.db() as db:
        for table in ("experiments","model_responses","evaluation_runs","response_evaluations","claim_verdicts"):
            where = ("run_id IN (?,?)" if table in ("experiments","model_responses") else
                     """eval_run_id IN (SELECT eval_run_id FROM evaluation_runs WHERE experiment_run_id IN (?,?)
                         AND eval_run_id NOT IN ('v3-baseline-pre04','v3-rem-pre04'))""")
            rows = db.execute(f"SELECT * FROM {table} WHERE {where} ORDER BY rowid",
                              tuple(arm[0] for arm in ARMS))
            hashes[table] = sha256(str([tuple(r) for r in rows]).encode()).hexdigest()
    return hashes


def main() -> None:
    ev = app.state.evaluations
    service = ev.service
    if service.allow_held_out:
        raise RuntimeError("Keep held-out access disabled")
    freeze = verifier_freeze()
    print("Dev freeze",freeze)
    original = original_hashes(service)
    for rid,old,new in ARMS:
        run = service.get(rid)
        expected = {f"pre-04:{lang}:{v}" for lang in ("en","hi","bn")
                    for v in ("canonical","paraphrase","false_premise")}
        if (run["split"]!="dev" or run["status"]!="COMPLETED" or run["is_mock"]
                or {r["prompt_id"] for r in run["responses"]} != expected):
            raise RuntimeError("Unexpected experiment")
        data = ev.evaluate(EvaluationRequest(experiment_run_id=rid,eval_run_id=new,
                                            split="dev",verifier_mode="deterministic"))
        if (data["status"]!="COMPLETED" or data["config"]["verifier_sha256"]!=freeze["verifier_sha256"]
                or len(data["responses"])!=9):
            raise RuntimeError("Incomplete replay")
    if original_hashes(service)!=original:
        raise RuntimeError("Stored originals changed")
    print("Original hashes unchanged",original)
    for i in (1,2):
        a,b = (ev.detail(arm[i]) for arm in ARMS)
        report = paired(a,b,ev.annotations())
        print(a["verifier_model"],report["overall"]["counts"])
        for arm in (a,b):
            rows = arm["responses"]
            print(arm["eval_run_id"], "drift", [r["prompt_id"] for r in rows if r["language_drift"]])
            print("Inline references",sum(len(r["explanation"].get("inline_citations",[])) for r in rows),
                  "invalid",sum(len(r["explanation"]["invalid_references"]) for r in rows))
        for key,val in report["overall"]["baseline"].items():
            if isinstance(val,dict) and "value" in val:
                print(key,*[(r[key]["numerator"],r[key]["denominator"]) for r in
                            (report["overall"]["baseline"],report["overall"]["remediated"])])
        for row in report["pairs"]:
            print(row["prompt_id"],row["before"],row["after"])
    print("Human annotations",len(ev.annotations()))


if __name__=="__main__":
    main()
