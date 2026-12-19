"""Run once from the repository root with python -m backend.pilot4."""
from time import sleep

from fastapi.testclient import TestClient

from .app.main import app

if __name__ == "__main__":
    with TestClient(app) as client:
        service = app.state.experiments
        baseline = service.get("0aa6766b125f4c63b2197d518a70b077")
        adapter = service.providers["ollama"]
        assert adapter.name == baseline["model"] and adapter.probe()["digest"] == baseline["config"]["digest"]
        assert [p.prompt_id for p in service.questions() if p.split == "dev" and p.scheme_id == "pre"][:9] == [
            r["prompt_id"] for r in baseline["responses"]]
        frozen = client.post("/api/remediations", json={"remediation_id":"rem-dev-v1"})
        print(frozen.text, flush=True)
        frozen.raise_for_status()
        result = client.post("/api/remediations/rem-dev-v1/run", json={
            "provider":"ollama","split":"dev","scheme_id":"pre","limit":9,"verifier_mode":"deterministic"})
        print(result.text, flush=True)
        result.raise_for_status()
        run = result.json()["experiment_run_id"]
        while run in service.active:
            sleep(10)
            status = service.get(run)
            print(status["status"], status["succeeded"], status["errors"], flush=True)
        service.pool.shutdown(wait=True)
        print(app.state.evaluations.detail(result.json()["eval_run_id"])["status"])
