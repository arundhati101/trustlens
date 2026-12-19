"""Eligibility checks for paired verifier reports."""
from collections import defaultdict

from fastapi import HTTPException

from .metrics import LANGUAGES, metrics


def cross_family(target: str, model: str, provider: str, verifier: str) -> bool:
    """Only the explicitly supported Llama/Gemini pairing is reportable."""
    def family(source: str, name: str) -> str | None:
        tag = name.strip().lower().split("/")[-1].split(":")[0]
        if source == "ollama" and tag.startswith("llama"):
            return "llama"
        if source == "gemini" and tag.startswith("gemini-"):
            return "gemini"
        return None

    return {family(target, model), family(provider, verifier)} == {"llama", "gemini"}


def paired_report(llm: dict, rules: dict, annotations: list[dict], experiment: dict,
                  final: bool) -> dict:
    if (any(llm["config"].get(k) != rules["config"].get(k) for k in ("version","verifier_sha256"))
            or llm["verifier_mode"] != "llm" or rules["verifier_mode"] != "deterministic"
            or not cross_family(experiment["provider"], experiment["model"],
                                llm["config"]["request"]["verifier_provider"], llm["verifier_model"])):
        raise HTTPException(409, "Require cross-family LLM and deterministic verification")
    if (experiment["is_mock"] or any(
            run["experiment_run_id"] != experiment["run_id"] or run["status"] != "COMPLETED"
            for run in (llm, rules))):
        raise HTTPException(409, "Both completed evaluations must use the same real experiment")
    left, right = ({r["response_id"]: r for r in run["responses"]} for run in (llm, rules))
    if not left or left.keys() != right.keys():
        raise HTTPException(409, "Mismatched response sets")

    # Only count a response once. Conflicting reviewer labels require adjudication.
    votes = defaultdict(set)
    for annotation in annotations:
        if annotation["response_id"] in left:
            votes[annotation["response_id"]].add(annotation["human_verdict"])
    labels = []
    counts = dict.fromkeys(LANGUAGES, 0)
    binary = {"PASS", "FAIL"}
    for rid, decisions in votes.items():
        if (len(decisions) == 1 and decisions <= binary
                and left[rid]["verdict"] in binary and right[rid]["verdict"] in binary):
            labels.append({"response_id": rid, "human_verdict": next(iter(decisions))})
            counts[left[rid]["language"]] += 1
    if final:
        if (experiment["split"] != "test" or experiment["status"] != "COMPLETED"
                or len(left) != experiment["total"] or experiment["config"]["request"]["pilot"]):
            raise HTTPException(409, "Final reporting requires the complete held-out experiment")
        if min(counts.values()) < 50:
            raise HTTPException(409, {"required_per_language": 50, "matched": counts})
    return {
        "scope": "final" if final else "calibration",
        "experiment_run_id": experiment["run_id"],
        "matched_annotations": counts,
        "required_per_language": 50,
        "excluded_labeled_responses": len(votes) - len(labels),
        "verifiers": {
            run["verifier_mode"]: dict(eval_run_id=run["eval_run_id"], model=run["verifier_model"],
                                       **metrics(run["responses"], labels))
            for run in (llm, rules)
        },
    }
