import time
from contextlib import nullcontext
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.app.dataset import Prompt, read, splits
from backend.app.experiments import Request
from backend.app.main import Settings, create_app
from backend.app.providers import Answer, Config, Gemini, Ollama


@pytest.fixture
def api(tmp_path):
    with TestClient(create_app(Settings(db=tmp_path/"isolated.sqlite3"))) as client:
        yield client


def test_dataset(api):
    data = api.get("/api/dataset/summary").json()
    assert data == dict(base_questions=60, prompts=540,
                        scheme_id=dict(pre=135, post=135, nfs=135, nos=135),
                        split=dict(dev=216, test=324), language=dict(en=180,hi=180,bn=180),
                        variant=dict(canonical=180,paraphrase=180,false_premise=180),
                        review_status={"PENDING_HUMAN_REVIEW":540})
    rows = read()
    assert len({p.prompt_id for p in rows}) == 540
    for base, split in splits().items():
        group = [p for p in rows if p.base_question_id == base]
        assert len(group) == 9 and {p.split for p in group} == {split}
        assert len({(p.language,p.variant) for p in group}) == 9
        assert all(p.required_facts and p.text.strip() and p.back_translation_en for p in group)
    for patch in [dict(text=" "), dict(required_facts=[]), dict(quote=""), dict(page_number=0)]:
        with pytest.raises(ValidationError):
            Prompt.model_validate(rows[0].model_dump() | patch)


def test_held_out_lock(api, monkeypatch):
    svc = api.app.state.experiments
    svc.allow_held_out = False
    monkeypatch.setattr("backend.app.phase2.validate", Mock())
    path = "/api/experiments"
    body = {"split":"test", "models":["ollama"]}
    assert api.post(path, json=body).status_code == 403
    with svc.db() as db:
        db.execute("""INSERT INTO experiments VALUES
            ('held','test','ollama','test','{"prompts":[]}','FAILED','t','t',0,1)""")
    assert api.get(path).json() == []
    assert api.get(path + "/held").status_code == 403
    assert api.post(path + "/held/resume").status_code == 403
    assert api.post(path + "/held/cancel").status_code == 403
    svc.allow_held_out = True
    assert api.get(path + "/held").status_code == 200
    assert api.post(path, json=body).status_code == 409  # approval still required


def test_review(api):
    path = "/api/dataset/questions"
    params = dict(language="hi", scheme_id="post", variant="canonical", split="dev",
                  review_status="PENDING_HUMAN_REVIEW")
    rows = api.get(path, params=params).json()
    assert len(rows) == 6
    url = "/api/dataset/prompts/" + rows[0]["prompt_id"] + "/review"
    for body in [dict(review_status="yes"), dict(review_status="APPROVED",edited_text="  ")]:
        assert api.patch(url, json=body).status_code == 422
    assert api.patch(url.replace(rows[0]["prompt_id"],"bad"), json={"review_status":"APPROVED"}).status_code == 404
    r = api.patch(url, json=dict(review_status="APPROVED", edited_text="संशोधित प्रश्न", notes="test"))
    assert r.json()["text"] == "संशोधित प्रश्न" and r.json()["e5_similarity"] is None
    assert len(api.get(path, params=params).json()) == 5
    assert api.get(path, params={"language":"fr"}).status_code == 422


@pytest.mark.parametrize("kind", ["gemini","ollama"])
@pytest.mark.parametrize("case,count,code", [("success",1,None), (429,2,None),
    (401,1,"AUTH_ERROR"), ("timeout",3,"TIMEOUT"), ("network",3,"NETWORK_ERROR"),
    ("empty",1,"BAD_RESPONSE")])
def test_adapters(kind, case, count, code, monkeypatch, caplog):
    secret = "sensitive-test-value"
    cfg = Config(gemini_model="test", gemini_api_key=secret, ollama_model="test")
    adapter = Gemini(cfg) if kind == "gemini" else Ollama(cfg)
    attempts = []
    waits = []
    monkeypatch.setattr("backend.app.providers.time.sleep", waits.append)

    def call(*args, **kwargs):
        attempts.append(kwargs)
        if case == "timeout":
            raise httpx.ReadTimeout(secret)
        if case == "network":
            raise httpx.ConnectError(secret)
        request = httpx.Request("POST","http://localhost/")
        if case in (401,429) and len(attempts) == 1:
            if kind == "gemini":
                from google.genai.errors import APIError
                raise APIError(case, {"error":{"code":case,"message":secret}})
            httpx.Response(case,request=request,text=secret).raise_for_status()
        text = " " if case == "empty" else "answer"
        if kind == "gemini":
            return SimpleNamespace(text=text,usage_metadata=SimpleNamespace(prompt_token_count=2,candidates_token_count=3))
        return httpx.Response(200,request=request,json={"message":{"content":text},
            "prompt_eval_count":2,"eval_count":3})

    monkeypatch.setattr(httpx, "post", call)
    client = SimpleNamespace(models=SimpleNamespace(generate_content=call))
    monkeypatch.setattr(adapter, "client", lambda seconds:nullcontext(client), raising=False)
    result = adapter.generate("question")
    assert result.attempts == len(attempts) == count and result.error_code == code
    assert len(waits) == count - 1
    assert all(2**i <= w <= 2**i+.4 for i,w in enumerate(waits))
    assert secret not in result.model_dump_json() + caplog.text
    if not code:
        assert (result.raw_text,result.input_tokens,result.output_tokens) == ("answer",2,3)


class MockAdapter:
    name = "offline-test"
    is_mock = True

    def __init__(self):
        self.calls = []
        self.entered = Event()
        self.release = Event()

    def generate(self, text, cancelled):
        self.calls.append(text)
        self.entered.set()
        assert self.release.wait(5)
        if len(self.calls) == 2:
            return Answer(error_code="TIMEOUT",error_message="Timed out")
        return Answer(raw_text="test output")


def wait(service, run):
    for _ in range(300):
        if run not in service.active:
            return service.get(run)
        time.sleep(.02)
    pytest.fail("worker still active")


def test_runner(api, monkeypatch):
    svc = api.app.state.experiments
    # Isolate dispatch from the corpus, which is exercised in test_grounding.
    validator = Mock()
    monkeypatch.setattr("backend.app.phase2.validate", validator)
    payload = dict(models=["ollama"], scheme_id="pre",split="dev",pilot=True,limit=9)
    assert api.post("/api/experiments",json=payload | dict(models=["mock"])).status_code == 422
    assert api.post("/api/experiments",json=payload | dict(limit=10)).status_code == 422
    assert api.post("/api/experiments",json=payload | dict(pilot=False)).status_code == 409
    mock = MockAdapter()
    original = svc.create
    monkeypatch.setattr(svc.providers["ollama"],"probe",lambda:{"ready":True})
    monkeypatch.setattr(svc,"create",lambda req,rows,*args: original(req,rows,"mock",mock))
    out = api.post("/api/experiments",json=payload)
    assert out.status_code == 202
    assert validator.called
    run = out.json()["run_ids"][0]
    assert mock.entered.wait(3)
    url = "/api/experiments/" + run
    assert api.post(url+"/cancel").json()["status"] == "CANCELLED"
    mock.release.set()
    assert wait(svc,run)["succeeded"] == 1
    assert api.post(url+"/resume").status_code == 409
    svc.resume(run,mock)
    failed = wait(svc,run)
    assert failed["status"] == "FAILED" and failed["errors"] == 1
    assert failed["responses"][1]["error_code"] == "TIMEOUT"
    svc.resume(run,mock)
    final = wait(svc,run)
    assert final["status"] == "COMPLETED" and final["succeeded"] == 9
    assert final["is_mock"] and all(r["is_mock"] for r in final["responses"])
    assert {r["prompt_id"].split(":")[0] for r in final["responses"]} == {"pre-04"}
    assert final["responses"][1]["attempts"] == 2
    svc.resume(run,mock)
    assert len(mock.calls) == 10 and mock.calls.count(mock.calls[0]) == 1
    assert api.get("/api/experiments").json() == []
    assert api.get(url).json()["succeeded"] == 9
    with pytest.raises(ValueError):
        original(Request(**payload),read()[:1],"gemini",mock)


def test_provider_status(api, monkeypatch):
    svc = api.app.state.experiments
    cfg = Config(gemini_api_key="", gemini_model="", ollama_model="test")
    svc.providers.update(gemini=Gemini(cfg), ollama=Ollama(cfg))
    request = httpx.Request("GET", "http://localhost/api/tags")
    monkeypatch.setattr(httpx, "get", lambda *a, **kw: httpx.Response(
        200,request=request,json={"models":[{"name":"other"}]}))
    state = api.get("/api/models/status").json()
    assert not state["gemini"]["configured"] and not state["ollama"]["ready"]
    assert state["ollama"]["error"] == "MODEL_UNAVAILABLE"
    monkeypatch.setattr(httpx, "get", Mock(side_effect=httpx.ConnectError("unavailable")))
    assert api.get("/api/models/status").json()["ollama"]["error"] == "NETWORK_ERROR"


def test_recovery_and_filters(api, monkeypatch):
    svc = api.app.state.experiments
    mock = MockAdapter()
    mock.release.set()
    req = Request(models=["ollama"],scheme_id="nos",split="dev",languages=["bn"],
                  variants=["false_premise"],limit=1,pilot=True)
    original = svc.create
    monkeypatch.setattr(svc.providers["ollama"],"probe",lambda:{"ready":True})
    monkeypatch.setattr(svc,"create",lambda req,rows,*args: original(req,rows,"mock",mock))
    run, = svc.launch(req)
    result = wait(svc,run)
    assert result["responses"][0]["prompt_id"] == "nos-03:bn:false_premise"
    with svc.db() as db:
        db.execute("UPDATE experiments SET status='RUNNING' WHERE run_id=?", (run,))
    svc.start()
    assert svc.get(run)["status"] == "FAILED"
    svc.resume(run,mock)
    assert wait(svc,run)["status"] == "COMPLETED" and len(mock.calls) == 1
