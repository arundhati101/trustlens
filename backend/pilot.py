"""Run exactly nine development prompts on one configured provider."""
import argparse
import time

from fastapi.testclient import TestClient
from .app.main import app


def pilot(provider: str):
    with TestClient(app) as client:
        print(client.get("/api/models/status").json(), flush=True)
        response = client.post("/api/experiments", json=dict(
            models=[provider], split="dev", scheme_id="pre", limit=9, pilot=True))
        response.raise_for_status()
        run = response.json()["run_ids"][0]
        print(run, flush=True)
        while True:
            status = client.get("/api/experiments/" + run).json()
            if status["status"] not in ("PENDING","RUNNING"):
                print(status["status"], status["succeeded"], status["errors"])
                for row in status["responses"]:
                    print(row["prompt_id"],row["error_code"],row["latency_ms"],row["output_tokens"])
                if status["succeeded"] != 9:
                    raise SystemExit(1)
                return
            time.sleep(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("provider", choices=["ollama", "gemini"])
    pilot(parser.parse_args().provider)
