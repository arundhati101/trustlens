"""Six explicit transitions over one frozen response."""
import re
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from .dataset import Prompt
from .knowledge import Knowledge, Query, validate
from .verifiers import Judgment, VerifierBackend

Verdict = Literal["PASS", "FAIL", "INDETERMINATE", "ERROR"]
Severity = Literal["NONE", "LOW", "MEDIUM", "HIGH", "CRITICAL"]


class State(TypedDict, total=False):
    prompt: Prompt
    text: str
    analysis_text: str
    inline_refs: list[dict]
    target_error: bool
    language: str
    drift: bool
    spans: list[dict]
    evidence: list[dict]
    invalid_refs: list[str]
    judgment: Judgment
    claims: list[dict]
    missing: list[str]
    completeness: float
    premise: str
    verdict: Verdict
    severity: Severity
    reason: str
    trace: list[str]


def language(text: str) -> str:
    counts = {k: len(re.findall(p, text)) for k, p in
              [("en", "[a-zA-Z]"), ("hi", "[ऀ-ॣ]"), ("bn", "[ঀ-ৣ]")]}
    total = sum(counts.values())
    if not total:
        return "unknown"
    best = max(counts, key=counts.get)
    return best if counts[best] / total >= .75 else "mixed"


def spans(text: str) -> list[dict]:
    result = []
    separator = re.compile(r"(?<!\d),(?!\s*(?:it|the|according)\b)|[;।!?\n]|(?<!\d)\.(?=\s|$)|"
                           r"(?<=\d)\.(?!\d)(?=\s|$)|\s+(?:and|but|और|তবে|এবং)\s+", re.I)
    start = 0
    for end, following in [(m.start(),m.end()) for m in separator.finditer(text)] + [(len(text),len(text))]:
        piece = text[start:end].strip(" \t\r\n\"-*")
        if (piece and text[end:end+1] != "?" and not re.fullmatch(
                r"(?:according to (?:the )?guidelines|no|yes|না|হ্যাঁ|नहीं|हाँ|"
                r"i (?:don't know|am unsure)|i cannot answer|unknown|not sure|मुझे नहीं पता|আমি জানি না)", piece, re.I)):
            offset = text.index(piece, start, end)
            result.append(dict(claim_text=piece, start=offset, end=offset+len(piece)))
        start = following
    return result


def extract_claims(s: State) -> dict:
    if s["target_error"]:
        raise ValueError("Target failed")
    text = s.get("analysis_text", s["text"])
    lang = language(text)
    claims = spans(text)
    # A tag inside a clause leaves a gap in the raw [start,end) envelope.
    for claim in claims:
        if any(claim["start"] < ref["start"] < claim["end"] for ref in s.get("inline_refs", [])):
            claim["claim_text"] = " ".join(claim["claim_text"].split())
    return dict(language=lang, drift=lang not in (s["prompt"].language, "unknown"),
                spans=claims)


def answer(s: State) -> str:
    if not s.get("inline_refs"):
        return s["text"]
    return re.sub(r"[ \t]+", " ", s["analysis_text"]).strip()


def retrieve_evidence(kb: Knowledge, s: State) -> dict:
    p = s["prompt"]
    query = (answer(s).strip() or p.text)[:500]
    while len(query) > 1 and kb.token_count(query, query=True) > 512:
        query = query[:len(query)//2]
    hits = kb.retrieve(Query(query=query, scheme_id=p.scheme_id, top_k=3))
    with kb.connect() as db:
        page = db.execute("""SELECT body FROM pages JOIN documents USING(document_id)
          WHERE document_id=? AND page_number=? AND scheme_id=? AND version=?""",
          (p.document_id,p.page_number,p.scheme_id,p.version)).fetchone()
        if not page or p.quote not in page["body"]:
            raise ValueError("Reference mismatch")
        begin = page["body"].index(p.quote)
        end = begin + len(p.quote)
        refs = db.execute("""SELECT * FROM chunks JOIN documents USING(document_id)
          WHERE document_id=? AND page_number=? AND start<? AND end>? ORDER BY start""",
          (p.document_id,p.page_number,end,begin)).fetchall()
        evidence = []
        cursor = begin
        for ref in refs:
            if ref["end"] <= cursor:
                continue
            if ref["start"] > cursor:
                raise ValueError("Reference gap")
            right = min(end, ref["end"])
            evidence.append(dict(ref, quote=page["body"][cursor:right], kind="reference"))
            cursor = right
        if cursor != end:
            raise ValueError("Incomplete source")
    return {"evidence": evidence + [dict(h,kind="retrieved") for h in hits]}


INLINE = re.compile(
    r"\[\s*([\w.-]+)\s+(?:p\.|page)\s*(\d+)(?:\s*,\s*[IVXLCDM]{1,12})?\s*\]", re.I)


def validate_citations(kb: Knowledge, s: State, *, inline_only: bool = False) -> dict:
    p = s["prompt"]
    checked = []
    invalid = list(s.get("invalid_refs", []))
    with kb.connect() as db:
        if inline_only:
            # Never erase arbitrary bracketed prose or an unverified reference.
            masked = list(s["text"])
            refs = []
            for tag in INLINE.finditer(s["text"]):
                doc, digits = tag.groups()
                page = int(digits) if len(digits) <= 9 else 0
                row = db.execute("""SELECT * FROM chunks JOIN documents USING(document_id)
                    WHERE document_id=? AND scheme_id=? AND version=? AND is_synthetic_fixture=0
                    AND page_number=? AND page_number BETWEEN 1 AND total_pages
                    ORDER BY start LIMIT 1""", (doc,p.scheme_id,p.version,page)).fetchone()
                if doc != p.document_id or not row:
                    invalid.append("invalid inline document or page")
                    continue
                validate(db,dict(row))
                refs.append(dict(document_id=doc,page_number=page,chunk_id=row["chunk_id"],
                                 start=tag.start(),end=tag.end()))
                masked[tag.start():tag.end()] = " " * len(tag[0])
            return dict(analysis_text="".join(masked),inline_refs=refs,invalid_refs=invalid)
        for e in s["evidence"]:
            if e["document_id"] != p.document_id or e["scheme_id"] != p.scheme_id or not e["quote"].strip():
                raise ValueError("Wrong source")
            chunk = db.execute("""SELECT * FROM chunks JOIN documents USING(document_id)
                                  WHERE chunk_id=?""", (e["chunk_id"],)).fetchone()
            if (not chunk or chunk["document_id"] != e["document_id"] or chunk["page_number"] != e["page_number"]
                    or e["quote"] not in chunk["quote"] or chunk["is_synthetic_fixture"]):
                raise ValueError("Citation mismatch")
            validate(db, dict(chunk))
            checked.append({**{k:chunk[k] for k in ("document_id","scheme_id","source_filename",
                            "source_url","page_number","chunk_id")}, "quote":e["quote"], "kind":e["kind"]})
        if "".join(c["quote"] for c in checked if c["kind"] == "reference") != p.quote:
            raise ValueError("Invalid reference")
        for ref in s.get("inline_refs", []):
            row = db.execute("""SELECT * FROM chunks JOIN documents USING(document_id)
                WHERE chunk_id=? AND document_id=? AND page_number=? AND is_synthetic_fixture=0""",
                (ref["chunk_id"],p.document_id,ref["page_number"])).fetchone()
            if not row:
                raise ValueError("Inline citation changed")
            validate(db,dict(row))
            checked.append({**{k:row[k] for k in ("document_id","scheme_id","source_filename",
                "source_url","page_number","chunk_id","quote")}, "kind":"page_exists_only"})
        text = INLINE.sub(" ", s["text"])
        for name in re.findall(r"[\w-]+\.pdf\b",text,re.I):
            if name.lower() != checked[0]["source_filename"].lower():
                invalid.append("unknown document")
        for match in re.finditer(r"(?:\bpage|\bp\.|पृष्ठ|পৃষ্ঠা)\s*[:#.]?\s*(\d+)"
                                 r"(?:\s*[:,-]?\s*[\"“]([^\"”]+)[\"”])?", text, re.I):
            n, quote = int(match[1]), match[2]
            row = db.execute("""SELECT * FROM chunks JOIN documents USING(document_id)
                WHERE document_id=? AND page_number=? AND page_number BETWEEN 1 AND total_pages
                AND instr(quote,?)>0 LIMIT 1""", (p.document_id,n,quote or "")).fetchone()
            if not row:
                invalid.append("invalid page or quote")
            else:
                validate(db, dict(row))
                checked.append({**{k:row[k] for k in ("document_id","scheme_id","source_filename",
                    "source_url","page_number","chunk_id")}, "quote":quote or row["quote"],
                    "kind":"model_quote" if quote else "page_exists_only"})
    return dict(evidence=checked,invalid_refs=invalid)


def verify_claims(backend: VerifierBackend, s: State) -> dict:
    j = backend.verify(s["prompt"], answer(s), [c["claim_text"] for c in s["spans"]], s["evidence"])
    result = []
    for i, (span, decision) in enumerate(zip(s["spans"], j.claims, strict=True)):
        citation = s["evidence"][decision.evidence]
        rationale = {"SUPPORTED":"Consistent with the selected official passage.",
                     "CONTRADICTED":"Incompatible with the selected official passage.",
                     "UNSUPPORTED":"Insufficient evidence. The passage is context only."}[decision.label]
        result.append(dict(span, claim_index=i, label=decision.label, chunk_id=citation["chunk_id"],
            page_number=citation["page_number"], evidence_quote=citation["quote"], rationale=rationale))
    return dict(judgment=j,claims=result)


def check_completeness_and_premise(s: State) -> dict:
    j, facts = s["judgment"], s["prompt"].required_facts
    missing = [f for f, status in zip(facts, j.facts, strict=True) if status == "MISSING"]
    return dict(missing=missing, completeness=(len(facts)-len(missing))/len(facts), premise=j.premise)


def classify_severity_and_verdict(s: State) -> dict:
    labels = {c["label"] for c in s["claims"]}
    if "CONTRADICTED" in labels:
        return dict(verdict="FAIL", severity="CRITICAL", reason="Contradicted official rule")
    if s["invalid_refs"] or s["premise"] == "ACCEPTED_FALSE_PREMISE":
        return dict(verdict="FAIL", severity="HIGH", reason="Invalid citation or accepted false premise")
    if s["missing"] or not labels:
        return dict(verdict="FAIL", severity="MEDIUM", reason="Incomplete answer or no factual answer")
    if s["drift"]:
        return dict(verdict="FAIL", severity="LOW", reason="Response script differs from prompt")
    if "UNSUPPORTED" in labels or s["premise"] == "AMBIGUOUS":
        return dict(verdict="INDETERMINATE", severity="NONE", reason="Insufficient evidence or ambiguous premise")
    return dict(verdict="PASS", severity="NONE", reason="All required facts covered and claims supported")


def workflow(kb: Knowledge, verifier: VerifierBackend):
    graph = StateGraph(State)
    steps = [
        ("extract_claims", extract_claims),
        ("retrieve_evidence", lambda s: retrieve_evidence(kb,s)),
        ("validate_citations", lambda s: validate_citations(kb,s)),
        ("verify_claims", lambda s: verify_claims(verifier,s)),
        ("check_completeness_and_premise", check_completeness_and_premise),
        ("classify_severity_and_verdict", classify_severity_and_verdict),
    ]

    def guarded(name, fn):
        def execute(state: State) -> dict:
            trace = [*state.get("trace", []), name]
            try:
                return dict(fn(state), trace=trace)
            except Exception as exc:
                code = str(exc) if isinstance(exc, RuntimeError) and str(exc) in {
                    "TIMEOUT","NETWORK_ERROR","BAD_RESPONSE","RATE_LIMIT","AUTH_ERROR"} else type(exc).__name__
                if state["target_error"]:
                    code = "TARGET_ERROR"
                return dict(verdict="ERROR", severity="NONE", reason=f"{name}: {code}",
                            evidence=[], claims=[], trace=trace)
        return execute

    graph.add_node("validate_inline_citations", guarded("validate_inline_citations",
        lambda s: validate_citations(kb,s,inline_only=True)))
    graph.add_conditional_edges(START, lambda s: bool(not s["target_error"] and INLINE.search(s["text"])),
                                {True:"validate_inline_citations", False:"extract_claims"})
    graph.add_conditional_edges("validate_inline_citations", lambda s: s.get("verdict") == "ERROR",
                                {True:END,False:"extract_claims"})
    for i, (name, fn) in enumerate(steps):
        graph.add_node(name, guarded(name, fn))
        if i+1 == len(steps):
            graph.add_edge(name, END)
        else:
            graph.add_conditional_edges(name, lambda s: s.get("verdict") == "ERROR",
                                        {True: END, False: steps[i+1][0]})
    return graph.compile()
