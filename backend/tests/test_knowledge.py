import subprocess
import socket
from threading import Thread
from time import sleep

import numpy as np
import pymupdf as fitz
import pytest
import uvicorn
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.app.extraction import chunks, extract
from backend.app.knowledge import MARKER, validate
from backend.app.main import ROOT, Settings, create_app


def synthetic(extra=""):
    with fitz.open() as doc:
        for word, script in [("orchard", None), ("कमल", fitz.UCDN_SCRIPT_DEVANAGARI),
                             ("কলম", fitz.UCDN_SCRIPT_BENGALI)]:
            page = doc.new_page()
            page.insert_text((50, 50), MARKER + " " + extra)
            if script:
                page.insert_font(fontname="Indic", fontbuffer=fitz.Font(script=script).buffer)
            page.insert_text((50, 90), (word + " ") * 6, fontname="Indic" if script else "helv")
        doc.new_page()
        return doc.tobytes(no_new_id=True)


@pytest.fixture
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("TRUSTLENS_EMBEDDER", "test")
    return Settings(db=tmp_path / "test.sqlite3", documents=tmp_path)


@pytest.fixture
def client(config):
    (config.documents / "pre.pdf").write_bytes(synthetic())
    (config.documents / "post.pdf").write_bytes(synthetic("second"))
    with TestClient(create_app(config)) as api:
        assert api.post("/api/ingestion").json()["chunks"] == 6
        yield api


def test_unicode():
    raw = synthetic()
    assert raw == synthetic()
    pages = extract(raw)
    assert len(pages) == 4 and not pages[-1].strip()
    for page, word in zip(pages, ["orchard", "कमल", "কলম"]):
        assert word in page
    text = "sample " * 500
    parts = list(chunks(text))
    assert parts == list(chunks(text)) and parts[1][0] == parts[0][1] - 150
    assert all(text[a:b] == q for a, b, q, _ in parts)


def test_reload(client, config):
    assert client.get("/api/health").json() == {
        "status": "ok", "mode": "fixture", "index_ready": True, "vectors": 6}
    kb = client.app.state.kb
    original = kb.index.read_bytes()
    assert client.post("/api/ingestion").json()["actions"]["pre"] == "UNCHANGED"
    assert original == kb.index.read_bytes()
    with TestClient(create_app(config)) as fresh:
        data = fresh.get("/api/ingestion").json()
        assert data["vectors"] == 6 and data["schemes"][0]["low_text_pages"] == [4]
        with kb.connect() as db:
            index = kb.load(db)
            assert index.ntotal == db.execute("select count(*) from chunks").fetchone()[0]
            assert np.allclose(np.linalg.norm(index.reconstruct_n(0, 6), axis=1), 1)
        (config.documents / "pre.pdf").write_bytes(synthetic("changed"))
        assert not fresh.get("/api/health").json()["index_ready"]
        assert fresh.post("/api/retrieve", json={"query":"orchard"}).status_code == 409
        assert fresh.post("/api/ingestion").json()["chunks"] == 6
        assert fresh.get("/api/schemes").json()["schemes"][0]["sha256"] != data["schemes"][0]["sha256"]
        kb.index.write_bytes(b"broken")
        assert fresh.get("/api/schemes").json()["vectors"] == 0
        assert fresh.post("/api/ingestion").json()["chunks"] == 6
        assert fresh.get("/api/schemes").json()["vectors"] == 6


def test_corrupt(client, config):
    (config.documents / "pre.pdf").write_bytes(b"%PDF-broken")
    (config.documents / "post.pdf").write_bytes(b"")
    data = client.post("/api/ingestion").json()
    assert data["chunks"] == 0
    assert data["actions"]["post"] == data["actions"]["pre"] == "INVALID_PDF"
    assert data["actions"]["nos"] == "MISSING_OFFICIAL_PDF"


@pytest.mark.parametrize("lang,word,page", [("en","orchard",1), ("hi","कमल",2), ("bn","কলম",3)])
def test_search(client, lang, word, page):
    request = dict(query=word, language=lang, scheme_id="pre", top_k=10)
    hits = client.post("/api/retrieve", json=request).json()
    assert len(hits) == 3 and all(h["scheme_id"] == "pre" for h in hits)
    hit = hits[0]
    assert hit["is_synthetic_fixture"] and hit["source_url"] is None
    assert hit["page_number"] == page and word in hit["quote"]
    assert hit["quote"] in extract(synthetic())[page-1]
    with client.app.state.kb.connect() as db:
        for change in [dict(document_id="unknown"), dict(page_number=0),
                       dict(page_number=5), dict(quote="tampered")]:
            with pytest.raises(HTTPException):
                validate(db, hit | change)
        db.execute("UPDATE chunks SET quote='tampered' WHERE chunk_id=?", (hit["chunk_id"],))
    assert client.post("/api/retrieve", json=request).status_code == 409


def test_boundaries(config):
    with TestClient(create_app(config)) as api:
        for change in [dict(query=""), dict(query="  "), dict(query="a"*501),
                       dict(top_k=0), dict(top_k=11), dict(language="de"), dict(top_k=True)]:
            assert api.post("/api/retrieve", json={"query":"q"} | change).status_code == 422
        assert api.post("/api/retrieve", json=dict(query="q",scheme_id="bad")).status_code == 404
        origin = "http://localhost:5173"
        r = api.options("/api/retrieve", headers={"Origin":origin,"Access-Control-Request-Method":"POST"})
        assert r.headers["access-control-allow-origin"] == origin
        assert "access-control-allow-origin" not in api.get("/api/health", headers={"Origin":"https://example.org"}).headers


def test_typescript_client(client):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(client.app, log_level="error", lifespan="off"))
        thread = Thread(target=server.run, kwargs={"sockets":[sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                sleep(.05)
            assert server.started
            subprocess.run(["node", "--experimental-strip-types", "frontend/check.mjs",
                            f"http://127.0.0.1:{port}/api"], cwd=ROOT, check=True, timeout=30)
        finally:
            server.should_exit = True
            thread.join(5)


def test_prefixes_and_query_budget(client, monkeypatch):
    kb = client.app.state.kb
    encoder = kb.embeddings.encoder
    calls = []
    original = encoder.encode

    def capture(values):
        calls.append(values)
        return original(values)

    monkeypatch.setattr(encoder, "encode", capture)
    texts = ["orchard", "कमल", "কলম"]
    kb.encode(texts)
    assert calls.pop() == ["passage: " + text for text in texts]
    for text in texts:
        assert client.post("/api/retrieve", json={"query": text}).status_code == 200
        assert calls.pop() == ["query: " + text]
    monkeypatch.setattr(kb, "token_count", lambda text, query: 513)
    assert client.post("/api/retrieve", json={"query": "long"}).status_code == 422
    assert not calls
