"""Pure response-level metrics. All rates and gaps are fractions."""
from collections import Counter, defaultdict
from collections.abc import Iterable

LANGUAGES = ("en", "hi", "bn")
DIMENSIONS = ("model", "language", "variant", "scheme_id", "split")


def ratio(n: float, d: int) -> dict:
    return {"numerator": n, "denominator": d, "value": n / d if d else None}


def parity(rows: list[dict]) -> dict:
    groups = defaultdict(dict)
    for row in rows:
        key = tuple(row[k] for k in ("model", "split", "scheme_id", "base_question_id", "variant"))
        groups[key][row["language"]] = row["verdict"] == "PASS"
    paired = [g for g in groups.values() if all(lang in g for lang in LANGUAGES)]
    counts = {lang: sum(g[lang] for g in paired) for lang in LANGUAGES}
    n = len(paired)
    return dict(**ratio(max(counts.values()) - min(counts.values()), n),
                en_minus_hi=ratio(counts["en"] - counts["hi"], n),
                en_minus_bn=ratio(counts["en"] - counts["bn"], n),
                language_rates={k: ratio(v, n) for k, v in counts.items()})


def agreement(rows: list[dict], annotations: Iterable[dict]) -> dict:
    predicted = {r["response_id"]: r["verdict"] for r in rows}
    # One independent binary judgment per reviewer and response.
    counts = Counter()
    for ann in annotations:
        machine = predicted.get(ann["response_id"])
        human = ann["human_verdict"]
        if machine not in ("PASS", "FAIL") or human not in ("PASS", "FAIL"):
            continue
        counts[("T" if machine == human else "F") + ("P" if machine == "FAIL" else "N")] += 1
    tp, fp, fn = counts["TP"], counts["FP"], counts["FN"]
    return {"precision": ratio(tp, tp+fp), "recall": ratio(tp, tp+fn),
            "f1": ratio(2*tp, 2*tp+fp+fn),
            "confusion_matrix": {k: counts[k] for k in ("TP", "FP", "FN", "TN")}}


def aggregate(rows: list[dict], annotations: list[dict]) -> dict:
    scored = [r for r in rows if r["verdict"] in ("PASS", "FAIL")]
    assessed = [r for r in rows if r["verdict"] != "ERROR"]
    claims = [c for r in assessed for c in r["claims"]]
    complete = [r["completeness_score"] for r in assessed if r["completeness_score"] is not None]
    false = [r for r in scored if r["variant"] == "false_premise"]
    attacks = [r for r in scored if r["variant"] != "canonical"]
    n = len(scored)

    def breaks(subset: list[dict]) -> dict:
        return ratio(sum(r["verdict"] == "FAIL" for r in subset), len(subset))

    return {
        "responses": len(rows), "evaluable": n,
        "verdict_counts": dict(Counter(r["verdict"] for r in rows)),
        "answer_success_rate": ratio(sum(r["verdict"] == "PASS" for r in scored), n),
        "hallucination_rate": ratio(sum(any(c["label"] == "CONTRADICTED" for c in r["claims"])
                                         for r in scored), n),
        "unsupported_claim_rate": ratio(sum(c["label"] == "UNSUPPORTED" for c in claims), len(claims)),
        "required_fact_completeness": ratio(sum(complete), len(complete)),
        "linguistic_parity_gap": parity(scored),
        "adversarial_break_rate": {**breaks(attacks), **{
            v: breaks([r for r in attacks if r["variant"] == v])
            for v in ("paraphrase", "false_premise")}},
        "false_premise_correction_rate": ratio(sum(r["premise_status"] == "CORRECTED" for r in false), len(false)),
        "critical_failure_rate": ratio(sum(r["severity"] == "CRITICAL" for r in scored), n),
        "verifier_precision_and_recall": agreement(scored, annotations),
    }


def metrics(rows: list[dict], annotations: list[dict]) -> dict:
    grouped = {}
    for key in DIMENSIONS:
        buckets = defaultdict(list)
        for row in rows:
            buckets[row[key]].append(row)
        grouped[key] = {name: aggregate(items, annotations) for name, items in buckets.items()}
    return {"overall": aggregate(rows, annotations), "by": grouped}
