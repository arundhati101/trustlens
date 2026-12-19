import pytest
from fastapi import HTTPException

from backend.app.reporting import cross_family, paired_report


def test_family_gate():
    assert cross_family("ollama","llama3:latest","gemini","gemini-3.5-flash-lite")
    assert cross_family("gemini","models/gemini-3.5-flash-lite","ollama","llama3:latest")
    for provider, name in [("ollama","llama3:latest"),("ollama","llama3:8b"),
                           ("gemini","llama3"),("ollama","unknown")]:
        assert not cross_family("ollama","llama3:latest",provider,name)


def test_paired_calibration():
    rows = [dict(response_id=f"{lang}-{i}", language=lang, split="test", model="llama3:latest",
                 scheme_id="pre", base_question_id=str(i), variant="canonical", verdict="FAIL",
                 claims=[], severity="MEDIUM", completeness_score=.5, premise_status="NOT_APPLICABLE")
            for lang in ("en","hi","bn") for i in range(50)]
    annotations = [dict(response_id=r["response_id"], human_verdict="FAIL") for r in rows]
    experiment = dict(run_id="sample", split="test", provider="ollama", model="llama3:latest",
                      is_mock=False, total=150, status="COMPLETED", config={"request":{"pilot":False}})
    llm = dict(eval_run_id="llm", experiment_run_id="sample", verifier_mode="llm",
               config={"request":{"verifier_provider":"gemini"}}, verifier_model="gemini-3.5-flash-lite",
               responses=rows, status="COMPLETED")
    rules = dict(llm, eval_run_id="rules", verifier_mode="deterministic", verifier_model="e5")
    for bad in (annotations[:-1]+annotations[:1], annotations+[dict(annotations[0],human_verdict="PASS")]):
        with pytest.raises(HTTPException):
            paired_report(llm,rules,bad,experiment,True)
    for changes in ({"is_mock":True},{"split":"dev"},{"total":151}):
        with pytest.raises(HTTPException):
            paired_report(llm,rules,annotations,experiment | changes,True)
    with pytest.raises(HTTPException):
        paired_report(llm,rules | {"responses":rows[:-1]},annotations,experiment,False)
    with pytest.raises(HTTPException):
        paired_report(llm | {"verifier_model":"llama3:latest"},rules,annotations,experiment,True)
    result = paired_report(llm,rules,annotations+annotations[:1],experiment,True)
    assert result["matched_annotations"] == {"en":50,"hi":50,"bn":50}
    for report in result["verifiers"].values():
        assert report["overall"]["verifier_precision_and_recall"]["confusion_matrix"]["TP"] == 150
    assert paired_report(llm,rules,[],experiment,False)["scope"] == "calibration"
