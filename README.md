# TrustLens

Milestone 1 of the [implementation plan](docs/implementation-context.md) checks the local request path for a multilingual scholarship information evaluation tool. It gives no scholarship advice.

React and TypeScript → Vite /api proxy → FastAPI and Pydantic → deterministic fixture adapter → SQLAlchemy and SQLite.

## Local setup

Use PowerShell from the repository root with Python 3.12 and Node 22.16.0. No credentials are needed. Optionally copy .env.example to .env to change the database path. Relative paths resolve from the repository root.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r backend/requirements.lock
npm.cmd --prefix frontend ci
.\.venv\Scripts\python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

In a second terminal at the root run

```powershell
npm.cmd --prefix frontend run dev -- --host 127.0.0.1 --strictPort
```

Open [TrustLens](http://127.0.0.1:5173), select a language and press **Run fixture**. Refresh to check persistence. Click a history row to reopen it. The UI shows the latest 20 records. SQLite retains earlier requests under artifacts by default. Keep both servers local since there is no authentication.

## Verification

```powershell
.\.venv\Scripts\python -m pytest -q
npm.cmd --prefix frontend run build
Invoke-RestMethod http://127.0.0.1:5173/api/fixtures -Method Post -ContentType application/json -Body '{"language":"bn"}'
```

The first two commands work without running servers after installation. The third checks the proxy and writes a synthetic Bengali fixture. See [OpenAPI docs](http://127.0.0.1:8000/docs) for health, models, datasets and fixture history.

## Scope and next steps

The only data is scripted language identification in backend/app/fixture.py. These samples have no official provenance or human review and must never enter benchmark metrics. No live providers, approved datasets, verifier or experimental results exist yet.

1. Review official guidelines for a consistent cycle, record URLs and hashes, verify extracted pages, and test scoped retrieval.
2. Build the reviewed pilot with splits by base question, then integrate and smoke-test both model adapters.
3. Validate citations and completeness, test paired metrics, and collect independent annotations before reporting results.
4. Add the dashboard and explorer, freeze the development intervention, compare held-out runs and export the audit report.
