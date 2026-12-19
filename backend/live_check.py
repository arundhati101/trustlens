"""Explicit local integration check. Requires the four pinned PDFs and E5 weights."""
import pytest
from backend.app.dataset import read, validate
from backend.benchmark import build

from fastapi.testclient import TestClient

from backend.app.extraction import chunks, extract
from backend.app.main import ROOT, Settings, create_app

QUERIES = {
    "en": "documents required for online application",
    "hi": "आवेदन के लिए कौन से दस्तावेज चाहिए",
    "bn": "আবেদনের জন্য কী কী নথি প্রয়োজন",
}


def test_official_e5(tmp_path):
    settings = Settings()
    assert settings.embedder == "real"
    folder = ROOT / settings.documents
    first = create_app(settings)
    first.state.experiments.path = tmp_path / "first.sqlite3"
    with TestClient(first) as api:
        result = api.post("/api/ingestion")
        assert result.status_code == 200, result.text
        print(result.json())
    second = create_app(settings)
    second.state.experiments.path = tmp_path / "second.sqlite3"
    with TestClient(second) as api:
        status = api.get("/api/schemes").json()
        assert api.get("/api/health").json() == {
            "status": "ok", "mode": "real", "index_ready": True, "vectors": status["vectors"]}
        kb = api.app.state.kb
        with kb.connect() as db:
            lengths = [kb.token_count(r[0]) for r in db.execute("SELECT quote FROM chunks")]
        print("Maximum passage tokens", max(lengths))
        print("Truncated chunks", sum(n > 512 for n in lengths))
        assert max(lengths) <= 448
        for sample in ("x ", "क ", "ক "):
            text = sample * 1000
            assert kb.token_count(text[:900]) > 448
            spans = list(chunks(text, token_count=kb.token_count))
            assert spans[0][0] == 0 and spans[-1][1] == len(text)
            assert all(kb.token_count(q) <= 448 and q == text[a:b] for a, b, q, _ in spans)
            assert all(x[0] < y[0] < x[1] for x, y in zip(spans, spans[1:]))
        assert status["vectors"] == sum(s["chunks"] for s in status["schemes"])
        for s in status["schemes"]:
            assert s["status"] == "INDEXED" and s["downloaded_at"] and not s["is_synthetic_fixture"]
            print(s["scheme_id"], s["total_pages"], s["chunks"])
        page = extract((folder / "nos.pdf").read_bytes())[6]
        assert "REGISTRATION PROCESS" in page
        for lang, query in QUERIES.items():
            response = api.post("/api/retrieve", json={
                "query": query, "scheme_id": "nos", "language": lang, "top_k": 1})
            assert response.status_code == 200, response.text
            hit = response.json()[0]
            assert hit["page_number"] == 7 and hit["quote"] in page
            assert not hit["is_synthetic_fixture"] and hit["scheme_id"] == "nos"
            print(lang, hit["page_number"], round(hit["score"], 4))


def test_grounding():
    kb = create_app(Settings()).state.kb
    rows = read()
    with kb.connect() as db:
        validate(rows, db)
        for source, saved in zip(build(db, kb.folder), rows, strict=True):
            assert source.model_copy(update={"e5_similarity":saved.e5_similarity,
                "back_translation_similarity":saved.back_translation_similarity}) == saved
        for changes in [dict(quote="tampered"),dict(document_id="unknown"),
                        dict(page_number=99),dict(split="dev")]:
            with pytest.raises(ValueError):
                validate([rows[0].model_copy(update=changes), *rows[1:]], db)
        with pytest.raises(ValueError):
            validate(rows[:-1], db)
