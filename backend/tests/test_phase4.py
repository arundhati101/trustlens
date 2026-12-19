"""All annotations and simulated providers in this module use a disposable database."""
import csv
import io
import json
import sqlite3
from copy import deepcopy
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.app.dataset import read
from backend.app.main import Settings, create_app
from backend.app.phase4_api import safe_cell
from backend.app.providers import Answer
from backend.app.remediation import LANG, Recipe, freeze, grounded, paired
from backend.tests.test_phase3 import SourceSlice


@pytest.fixture
def pilot(tmp_path):
    app = create_app(Settings(db=tmp_path/"qa.sqlite3",allow_held_out=False))
    service = app.state.experiments
    prompts = [p for p in read() if p.base_question_id=="pre-04" and p.split=="dev"]
    source = SourceSlice(prompts[0])
    source.db.execute("INSERT INTO manifest VALUES('test','checksum')")
    source.load = lambda db: object()
    app.state.evaluations.kb = source
    with TestClient(app) as client:
        yield client,service,source,prompts
    source.db.close()


def test_freeze_and_gate(pilot):
    client,service,source,_ = pilot
    path = "/api/remediations"
    recipe = Recipe(remediation_id="trial")
    assert freeze(recipe,"checksum").config_sha256 == freeze(recipe,"checksum").config_sha256
    assert freeze(recipe,"different").config_sha256 != freeze(recipe,"checksum").config_sha256
    assert client.post(path,json=dict(recipe.model_dump(),frozen_on_split="test")).status_code==422
    body = dict(provider="ollama",split="dev")
    assert client.post(path+"/trial/run",json=body).status_code==404
    saved = client.post(path,json=recipe.model_dump()).json()
    assert saved["config_sha256"] == freeze(recipe,"checksum").config_sha256
    assert client.post(path,json=dict(recipe.model_dump(),retrieval_top_k=1)).status_code==409
    assert client.get(path).json()==[saved]
    with service.db() as db,pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE remediation_configs SET snapshot='{}'")
    body["split"]="test"
    assert client.post(path+"/trial/run",json=dict(body,allow_test=True)).status_code==403
    service.allow_held_out=True
    assert client.post(path+"/trial/run",json=body).status_code==403
    source.db.execute("UPDATE manifest SET checksum='changed'")
    assert client.post(path+"/trial/run",json=dict(body,allow_test=True)).status_code==409


def test_grounded_multilingual(pilot):
    _,_,source,prompts=pilot
    cfg=freeze(Recipe(remediation_id="trial"),"checksum")
    for p in prompts:
        result=grounded(source,p,cfg)
        assert p.text in result and LANG[p.language] in result
        assert f"[{p.document_id} p.3]\n{p.quote}" in result
    for change in ({"quote":"invented"},{"page_number":42},{"is_synthetic_fixture":True},{"scheme_id":"nos"}):
        original=source.hit
        source.hit=original|change
        with pytest.raises(HTTPException):
            grounded(source,prompts[0],cfg)
        source.hit=original


def test_paired_math():
    def sample(outcomes):
        rows=[dict(model="test",split="dev",language="en",scheme_id="pre",base_question_id=str(i),
                   response_id=str(i),prompt_id=str(i),variant="canonical",is_mock=True,verdict=v,
                   claims=[],completeness_score=0,severity="NONE") for i,v in enumerate(outcomes.split())]
        return dict(status="COMPLETED",config=dict(target_model="test"),verifier_mode="deterministic",
                    verifier_model="rules",responses=rows)
    a=sample("FAIL PASS PASS FAIL FAIL ERROR")
    b=sample("PASS FAIL PASS FAIL PASS INDETERMINATE")
    b["responses"].reverse()
    result=paired(a,b,[])
    assert result["overall"]["counts"]==dict(fixed=2,regressed=1,unchanged_pass=1,unchanged_fail=1,indeterminate_or_error=1)
    assert result["by"]["language"]["en"]["delta"]["answer_success_rate"]["value"]==pytest.approx(.2)
    assert result["by"]["variant"]["canonical"]["delta"]["linguistic_parity_gap"]["value"] is None
    assert result["overall"]["delta"]["verifier_precision_and_recall"]["precision"]["value"] is None
    for field in ("prompt_id","model","is_mock","verifier_mode","verifier_model"):
        bad=deepcopy(b)
        target=bad if field.startswith("verifier") else bad["responses"][0]
        target[field]=False if field=="is_mock" else "other"
        with pytest.raises(HTTPException):
            paired(a,bad,[])


def test_launch_compare_and_validation(pilot):
    client,service,_,prompts=pilot
    adapter=Mock(name="test_transport")
    adapter.name="local-test"
    adapter.is_mock=False
    adapter.probe.return_value=dict(ready=True,digest="test")
    adapter.generate.return_value=Answer(raw_text="Link Aadhaar.",attempts=1)
    service.providers["ollama"]=adapter
    answers=["=हिन्दी বাংলা","+hi","-hi","@hi"]
    config=dict(prompts=[dict(id=p.prompt_id,text=p.text,lang=p.language,variant=p.variant,
                              review=p.review_status,document_id=p.document_id) for p in prompts[:4]],digest="test")
    import hashlib
    config["selection_sha256"]=hashlib.sha256(json.dumps(config["prompts"]).encode()).hexdigest()
    with service.db() as db:
        db.execute("INSERT INTO experiments VALUES(?,?,?,?,?,?,?,?,?,?)",
                   ("baseline","dev","ollama",adapter.name,json.dumps(config),"COMPLETED","t","t",0,4))
        for p,raw in zip(prompts,answers):
            db.execute("INSERT INTO model_responses VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       ("baseline",p.prompt_id,p.language,p.variant,raw,0,None,None,1,None,None,"t",0))
    result=client.post("/api/evaluations",json=dict(experiment_run_id="baseline",eval_run_id="qa",
                                                    verifier_mode="deterministic"))
    assert result.is_success
    rows=result.json()["responses"]
    assert len(rows)==4
    with service.db() as db:
        for row,v in zip(rows,["FAIL","FAIL","PASS","PASS"]):
            db.execute("UPDATE response_evaluations SET verdict=? WHERE response_id=?",(v,row["response_id"]))
    url="/api/validation/summary?eval_run_id=qa"
    empty=client.get(url).json()
    assert empty["progress"]==0 and all(empty[k]["value"] is None for k in ("precision","recall","f1"))
    for row,h in zip(rows,["FAIL","PASS","FAIL","PASS"]):
        assert client.post("/api/annotations",json=dict(response_id=row["response_id"],annotator_id="temporary",
                           human_verdict=h,human_severity="LOW")).status_code==201
    v=client.get(url).json()
    assert v["confusion_matrix"]==dict(TP=1,FP=1,FN=1,TN=1)
    assert v["progress"]==4 and v["target_per_language"]==50 and v["target"]==150
    assert v["per_language"]==dict(en=2,hi=1,bn=1)
    assert len(v["disagreements"])==2 and all(v[k]["value"]==.5 for k in ("precision","recall","f1"))
    export=client.get("/api/exports/qa?format=json")
    assert export.json()["validation"] == v
    assert export.headers["human_annotations_count"]=="4" and export.json()["is_mock"] is False
    assert [r["raw_text"] for r in export.json()["responses"]]==answers
    csvfile=client.get("/api/exports/qa?format=csv")
    assert csvfile.content.startswith(b"\xef\xbb\xbf")
    records=list(csv.DictReader(io.StringIO(csvfile.content.decode("utf-8-sig"))))
    assert [r["raw_text"] for r in records]==["'"+x for x in answers]
    assert all(r["eval_run_id"]=="qa" and r["verifier_mode"]=="deterministic" for r in records)
    for value in ("\tx","\rx","  =x"):
        assert safe_cell(value)=="'"+value
    assert client.post("/api/remediations",json={"remediation_id":"trial"}).is_success
    launched=client.post("/api/remediations/trial/run",json=dict(provider="ollama",split="dev",scheme_id="pre",limit=4))
    assert launched.status_code==202
    service.pool.shutdown(wait=True)
    assert adapter.generate.call_count==4 and prompts[0].quote in adapter.generate.call_args.args[0]
    comparison=client.get("/api/remediations/compare",params=dict(baseline_eval_id="qa",
                          remediated_eval_id=launched.json()["eval_run_id"]))
    assert comparison.is_success,comparison.text
    assert len(comparison.json()["pairs"])==4
    assert client.get("/api/remediations/jobs").json()[0]["phase"]=="COMPLETED"
