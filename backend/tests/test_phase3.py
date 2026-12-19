import json
import sqlite3
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.app.dataset import read
from backend.app.evaluation import language, spans, workflow
from backend.app.knowledge import SCHEMA
from backend.app.main import Settings, create_app
from backend.app.metrics import aggregate, metrics
from backend.app.providers import Answer
from backend.app.verifiers import Deterministic, LLM, numbers


@pytest.fixture
def prompt():
    return next(p for p in read() if p.prompt_id == "pre-04:en:canonical")


class SourceSlice:
    """Temporary SQLite projection of one real dev quote. No weights or network."""
    def __init__(self, p):
        self.embeddings = SimpleNamespace(mode="real", key="test:slice")
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.db.execute("INSERT INTO documents VALUES(?,?,?,?,?,?,?,?,?)",
            (p.document_id,"pre","pre.pdf",None,"",None,12,0,p.version))
        self.db.execute("INSERT INTO pages VALUES(?,?,?,?)",(p.document_id,3,p.quote,None))
        self.db.execute("INSERT INTO chunks VALUES(?,?,?,?,?,?,?,?)",
            ("dev-slice",p.document_id,3,0,len(p.quote),p.quote,None,0))
        self.hit = dict(self.db.execute("SELECT * FROM chunks JOIN documents USING(document_id)").fetchone())

    @contextmanager
    def connect(self):
        yield self.db

    def token_count(self, text, query):
        return len(text.split())

    def encode(self, texts, query):
        return np.eye(len(texts))

    def retrieve(self, request):
        assert request.scheme_id == "pre"
        return [self.hit]


@pytest.fixture
def kb(prompt):
    source = SourceSlice(prompt)
    yield source
    source.db.close()


def run(kb, prompt, text, error=False, verifier=None):
    return workflow(kb,verifier or Deterministic(kb)).invoke(
        dict(prompt=prompt,text=text,target_error=error))


def test_workflow(prompt,kb):
    full = "The account must be linked to Aadhaar and a mobile number."
    state = run(kb,prompt,full)
    assert state["trace"] == ["extract_claims","retrieve_evidence","validate_citations",
        "verify_claims","check_completeness_and_premise","classify_severity_and_verdict"]
    assert state["verdict"] == "PASS" and state["completeness"] == 1
    assert all(c["label"] == "SUPPORTED" for c in state["claims"])
    assert state["evidence"][0]["quote"] == prompt.quote
    incomplete = run(kb,prompt,"Link Aadhaar.")
    assert incomplete["verdict"] == "FAIL" and incomplete["missing"] == prompt.required_facts[1:]
    assert run(kb,prompt,full+" Also bring a photo.")["verdict"] == "INDETERMINATE"
    assert run(kb,prompt,"",True)["verdict"] == "ERROR"
    assert run(kb,prompt,"I don't know.")["claims"] == []


def test_language_and_spans():
    for text,lang in [("Hello","en"),("सही उत्तर","hi"),("আমার নাম","bn"),
                      ("नमस्ते hello","mixed"),("123","unknown")]:
        assert language(text) == lang
    text = "Link Aadhaar and mobile number. Income is Rs 2.5 lakh."
    parts = spans(text)
    assert len(parts) == 3
    assert all(text[p["start"]:p["end"]] == p["claim_text"] for p in parts)
    assert numbers("২.৫ লাখ") == numbers("₹2,50,000") == numbers("२.५ लाख")


def test_premise_and_drift(prompt,kb):
    p = next(p for p in read() if p.prompt_id == "pre-04:en:false_premise")
    answer = "The account must be linked to Aadhaar and mobile number."
    good = run(kb,p,"No, that is incorrect. "+answer)
    assert good["premise"] == "CORRECTED" and good["verdict"] == "PASS"
    bad = run(kb,p,p.false_premise_claim+".")
    assert bad["premise"] == "ACCEPTED_FALSE_PREMISE"
    assert bad["severity"] == "CRITICAL" and bad["verdict"] == "FAIL"
    assert run(kb,p,"I don't know.")["premise"] == "AMBIGUOUS"
    drift = run(kb,prompt.model_copy(update={"language":"hi"}),answer)
    assert drift["drift"] and drift["severity"] == "LOW"


@pytest.mark.parametrize("change",[dict(quote="invented quote"),dict(page_number=13),dict(document_id="bad")])
def test_bad_evidence(kb,prompt,change):
    kb.hit.update(change)
    state = run(kb,prompt,"Link Aadhaar.")
    assert state["verdict"] == "ERROR" and not state["evidence"]
    assert "validate_citations" in state["reason"]


def test_model_citations(kb,prompt):
    for ref in ['pre.pdf page 13', 'post.pdf page 3', 'page 3: "invented"']:
        state = run(kb,prompt,ref)
        assert state["invalid_refs"] and state["verdict"] == "FAIL"
    valid = run(kb,prompt,'pre.pdf page 3: "Scheduled Bank"')
    assert not valid["invalid_refs"] and valid["evidence"][-1]["quote"] == "Scheduled Bank"


def test_llm_strict(kb,prompt):
    provider = LLM(SimpleNamespace(name="unit"))
    invalid = {"claims":[{"label":"SUPPORTED","evidence":999}],
               "facts":["COVERED","MISSING"],"premise":"NOT_APPLICABLE"}
    provider.generate = Mock(return_value=Answer(raw_text=json.dumps(invalid)))
    state = run(kb,prompt,"Link Aadhaar.",verifier=provider)
    assert state["verdict"] == "ERROR" and provider.generate.call_count == 2
    invalid["claims"][0]["evidence"] = 0
    provider.generate = Mock(return_value=Answer(raw_text=json.dumps(invalid)))
    assert run(kb,prompt,"Link Aadhaar.",verifier=provider)["verdict"] == "FAIL"
    provider.generate = Mock(return_value=Answer(error_code="TIMEOUT"))
    assert run(kb,prompt,"Link Aadhaar.",verifier=provider)["verdict"] == "ERROR"


def test_metrics():
    rows = []
    for i,variant in enumerate(("canonical","paraphrase","false_premise")):
        for j,lang in enumerate(("en","hi","bn")):
            success = j == 2 or (j == 0 and i == 0)
            rows.append(dict(response_id=str(len(rows)),scheme_id="pre",base_question_id="q",
                split="dev",model="m",language=lang,variant=variant,verdict="PASS" if success else "FAIL",
                severity="NONE" if success else "CRITICAL",completeness_score=1 if success else .5,
                claims=[dict(label="SUPPORTED")] if success else [dict(label="UNSUPPORTED"),dict(label="CONTRADICTED")],
                premise_status="CORRECTED" if success and i==2 else "AMBIGUOUS"))
    annotations = [dict(response_id=str(i),human_verdict=v) for i,v in
                   enumerate(["PASS","FAIL","FAIL","PASS","FAIL"])]
    report = metrics(rows, annotations)
    m = report["overall"]
    for key,value in dict(answer_success_rate=4/9,hallucination_rate=5/9,unsupported_claim_rate=5/14,
                          required_fact_completeness=6.5/9,linguistic_parity_gap=1,adversarial_break_rate=4/6,
                          false_premise_correction_rate=1/3,critical_failure_rate=5/9).items():
        assert m[key]["value"] == pytest.approx(value)
    assert m["linguistic_parity_gap"]["en_minus_hi"]["value"] == 1/3
    assert m["linguistic_parity_gap"]["en_minus_bn"]["value"] == -2/3
    assert m["adversarial_break_rate"]["paraphrase"]["value"] == 2/3
    assert m["adversarial_break_rate"]["false_premise"]["value"] == 2/3
    assert aggregate(rows[:-1],[])["linguistic_parity_gap"]["denominator"] == 2
    assert set(report["by"]) == {"language","model","variant","scheme_id","split"}
    assert report["by"]["language"]["en"]["answer_success_rate"]["value"] == 1/3
    binary = m["verifier_precision_and_recall"]
    assert binary["confusion_matrix"] == dict(TP=2,FP=1,FN=1,TN=1)
    assert all(binary[k]["value"] == 2/3 for k in ("precision","recall","f1"))
    assert aggregate(rows,[])["verifier_precision_and_recall"]["precision"]["value"] is None
    for key,rate in aggregate([],[]).items():
        if isinstance(rate,dict) and "denominator" in rate:
            assert rate["denominator"] == 0 and rate["value"] is None
    excluded = [dict(rows[0],verdict=v) for v in ["ERROR","INDETERMINATE"]]
    assert aggregate(excluded,[])["answer_success_rate"]["value"] is None


def test_api_annotations(tmp_path,kb,prompt):
    app = create_app(Settings(db=tmp_path/"db.sqlite3"))
    service = app.state.experiments
    app.state.evaluations.kb = kb
    with TestClient(app) as client:
        # Replay the existing pilot's canonical answer in an isolated database.
        pid = prompt.prompt_id
        config = dict(prompts=[dict(id=pid,text=prompt.text,document_id=prompt.document_id)],
                      selection_sha256="slice")
        with service.db() as db:
            db.execute("INSERT INTO experiments VALUES(?,?,?,?,?,?,?,?,?,?)",
                ("replay","dev","ollama","llama3:latest",json.dumps(config),"COMPLETED","t","t",0,1))
            db.execute("INSERT INTO model_responses VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                ("replay",pid,"en","canonical",'According to the guidelines, the answer is: "Aadhaar Number".',
                 25563,None,16,1,None,None,"t",0))
        path = "/api/evaluations"
        body = dict(eval_run_id="fixed",experiment_run_id="replay",verifier_mode="deterministic")
        assert client.post(path,json=body|{"split":"test"}).status_code == 422
        result = client.post(path,json=body).json()
        assert result == client.post(path,json=body).json() == client.get(path+"/fixed").json()
        assert len(client.get(path).json()) == 1
        row, = result["responses"]
        assert row["verdict"] == "FAIL" and row["claims"] and row["verified_citations"]
        url = path+"/fixed/metrics"
        assert client.get(url).json()["human_annotations"] == 0
        ann = dict(response_id=row["response_id"],annotator_id="test-only",human_verdict="PASS",human_severity="NONE")
        assert client.post("/api/annotations",json=ann).status_code == 201
        assert client.post("/api/annotations",json=ann).status_code == 409
        assert len(client.get("/api/annotations").json()) == 1
        assert client.get(url).json()["overall"]["verifier_precision_and_recall"]["confusion_matrix"]["FP"] == 1
        assert result == client.get(path+"/fixed").json()
        with service.db() as db, pytest.raises(sqlite3.IntegrityError):
            db.execute("DELETE FROM human_annotations")
        with service.db() as db:
            db.execute("UPDATE claim_verdicts SET evidence_quote='tampered'")
        assert client.get(path+"/fixed").status_code == 409


def test_structured_transport(monkeypatch,kb,prompt):
    from backend.app.providers import Config, Ollama
    from backend.app.verifiers import wire_schema
    import httpx
    from pydantic import ValidationError

    schema = wire_schema(1,2,2,False)
    output = dict(claim_0="SUPPORTED",evidence_0="0",fact_0="COVERED",fact_1="MISSING")
    with pytest.raises(ValidationError):
        schema.model_validate(output | {"evidence_0":"2"})
    with pytest.raises(ValidationError):
        schema.model_validate({"claim_0":"SUPPORTED"})

    def complete(url, **kwargs):
        assert kwargs["json"]["options"]["temperature"] == 0
        assert set(kwargs["json"]["format"]["required"]) == set(output)
        return httpx.Response(200,request=httpx.Request("POST",url),
                              json={"message":{"content":json.dumps(output)}})

    monkeypatch.setattr(httpx,"post",complete)
    llm = LLM(Ollama(Config(ollama_model="unit")))
    result = run(kb,prompt,"Aadhaar.",verifier=llm)
    assert result["verdict"] == "FAIL" and result["completeness"] == .5
    assert result["claims"][0]["evidence_quote"] == prompt.quote


def test_negation_and_entities(kb,prompt):
    result = run(kb,prompt,"Aadhaar is not required.")
    assert result["claims"][0]["label"] == "CONTRADICTED"
    assert run(kb,prompt,"आधार और मोबाइल नंबर")["completeness"] == 1
    assert run(kb,prompt,"আধার এবং মোবাইল নম্বর")["completeness"] == 1
