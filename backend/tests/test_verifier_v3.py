import pytest
from fastapi import HTTPException

from backend.app.eval_api import verifier_freeze
from backend.tests.test_phase3 import kb, prompt, run


@pytest.mark.parametrize("lang,text", [
    ("en","The account must be linked to Aadhaar and a mobile number."),
    ("hi","आधार और मोबाइल नंबर जोड़ना चाहिए।"),
    ("bn","আধার এবং মোবাইল নম্বর যুক্ত থাকতে হবে।"),
])
def test_citation_invariance(kb,prompt,lang,text):
    p = prompt.model_copy(update={"language":lang})
    tag = f"[{p.document_id} p.3]"
    raw = f"{tag} {text} [{p.document_id} p.3, III]"
    original = run(kb,p,text)
    tagged = run(kb,p,raw)
    assert tagged["trace"][:2] == ["validate_inline_citations","extract_claims"]
    assert tagged["text"] == raw and not tagged["invalid_refs"]
    assert tagged["language"] == lang and not tagged["drift"]
    assert [r["kind"] for r in tagged["evidence"][-2:]] == ["page_exists_only"]*2
    assert tagged["verdict"] == original["verdict"] != "ERROR"
    assert tagged["completeness"] == original["completeness"]
    assert [(c["label"],c["claim_text"]) for c in tagged["claims"]] == [
        (c["label"],c["claim_text"]) for c in original["claims"]]
    for c in tagged["claims"]:
        assert raw[c["start"]:c["end"]] == c["claim_text"]


def test_bad_inline_refs_and_real_drift(kb,prompt):
    for tag in ("[wrong-id p.3]",f"[{prompt.document_id} p.13]",f"[{prompt.document_id} p.0]"):
        result = run(kb,prompt,"Link Aadhaar and mobile number. "+tag)
        assert result["invalid_refs"] and result["verdict"] == "FAIL"
        assert not result["inline_refs"]
    tag = f"[{prompt.document_id} p.3]"
    p = prompt.model_copy(update={"language":"hi"})
    assert run(kb,p,"Link Aadhaar and mobile number. "+tag)["drift"]
    only = run(kb,p,tag)
    assert only["language"] == "unknown" and not only["claims"] and only["verdict"] == "FAIL"
    assert run(kb,prompt,"[Bring a photo] "+tag)["claims"][0]["claim_text"] == "[Bring a photo]"
    kb.db.execute("UPDATE pages SET body='tampered'")
    broken = run(kb,prompt,tag)
    assert broken["verdict"]=="ERROR" and broken["trace"]==["validate_inline_citations"]


def test_inline_span(kb,prompt):
    raw = f"The account [{prompt.document_id} p.3] needs Aadhaar."
    result = run(kb,prompt,raw)
    claim, = result["claims"]
    assert claim["claim_text"]=="The account needs Aadhaar"
    assert raw[claim["start"]:claim["end"]] == raw[:-1]
    ref, = result["inline_refs"]
    assert raw[ref["start"]:ref["end"]] == f"[{prompt.document_id} p.3]"


def test_dev_freeze(monkeypatch):
    from pathlib import Path
    freeze = verifier_freeze()
    assert freeze["version"]=="phase3-v3" and freeze["frozen_on_split"]=="dev"
    original = Path.read_text
    def drift(path, **kwargs):
        return original(path,**kwargs) + ("# drift" if path.name=="evaluation.py" else "")
    monkeypatch.setattr(Path,"read_text",drift)
    with pytest.raises(HTTPException,match="Frozen verifier"):
        verifier_freeze()
