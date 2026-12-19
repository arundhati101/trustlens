from fastapi.testclient import TestClient

from backend.app.main import Settings, create_app


def test_offline_round_trip(tmp_path):
    settings = Settings(db=tmp_path / "nested" / "test.sqlite", embedder="real")
    saved = []
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/health").json() == {
            "status": "ok", "mode": "real", "index_ready": False, "vectors": 0}
        assert client.get("/api/models").json()[0]["mode"] == "fixture"
        assert client.get("/api/datasets").json() == []
        assert client.get("/api/fixtures").json() == []
        for language, word in [("en", "English"), ("hi", "हिंदी"), ("bn", "বাংলা")]:
            response = client.post("/api/fixtures", json={"language": language})
            assert response.status_code == 201
            row = response.json()
            assert row["mode"] == "fixture" and word in row["answer"]
            saved.append(row)

    with TestClient(create_app(settings)) as client:
        assert client.get("/api/fixtures").json() == saved[::-1]


def test_reject_invalid_input(tmp_path):
    with TestClient(create_app(Settings(db=tmp_path / "test.sqlite"))) as client:
        for body in [{}, {"language": "fr"}, {"language": "en", "mode": "live"}]:
            assert client.post("/api/fixtures", json=body).status_code == 422
        assert client.get("/api/fixtures").json() == []
