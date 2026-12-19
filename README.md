# TrustLens · Stress-testing GenAI for linguistic equity

Phase 4 adds the [research dashboard and frozen remediation workflow](docs/phase4.md). See the [Phase 4 QA record](docs/phase4-qa.md) for the paired dev pilot. On Windows use `OMP_NUM_THREADS=2` and `OPENBLAS_NUM_THREADS=1` before importing the backend. The included `.\start-backend.ps1` sets both.

Phase 3 evaluates stored development responses with a six-stage LangGraph workflow. The [evaluation guide](docs/phase3.md) covers backend selection, evidence checks, metrics, independent annotations and limitations. See the [Phase 3 QA record](docs/phase3-qa.md) for the pilot and tests.

Phase 2 adds a 540-prompt draft, human review, model adapters and resumable SQLite experiments. See the [Phase 2 runbook](docs/phase2.md) for review, provider setup, pilots and full-run commands, and the [QA record](docs/phase2-qa.md) for executed checks and limitations. Use [OpenAPI](http://127.0.0.1:8000/docs) for the endpoints.

## Phase 1 foundation

Local multilingual evidence retrieval for the [TrustLens specification](docs/implementation-context.md). This workspace searches historical Ministry of Tribal Affairs guidelines. It does not decide eligibility, validate current rules or score model answers.

## Setup on Windows

Use PowerShell at the repository root. Tested with Python 3.12.3, Node 22.16.0 and npm 11.7.0. The integration test needs Node even if only running pytest. No credentials required.

```powershell
py -3.12 -m venv .venv
.venv/Scripts/python -m pip install -r backend/requirements.lock
npm.cmd --prefix frontend ci
.venv/Scripts/python -m backend.app.sources
.venv/Scripts/python -m backend.weights
.venv/Scripts/python -X utf8 -m pytest -q --tb=short backend/tests backend/live_check.py -s
npm.cmd --prefix frontend run build
```

The combined check ingests the real documents, reloads the index and tests three queries against physical PDF page 7 of nos.pdf. It requires all four source files and the [E5 weights](https://huggingface.co/intfloat/multilingual-e5-small). For offline CI without the PDFs or weights run `.venv/Scripts/python -X utf8 -m pytest -q --tb=short`. This runs the original smoke tests plus isolated synthetic tests. Only tests explicitly setting TRUSTLENS_EMBEDDER=test use token hashing. FAISS, PyMuPDF, SQLite, HTTP and the TypeScript client run in both setups.

## Run locally

Start one backend worker in the first terminal. The Windows launcher sets two OpenMP threads and one OpenBLAS thread before Python starts to reduce CPU contention.

```powershell
.\start-backend.ps1
```

Start Vite in a second terminal from the same directory.

```powershell
npm.cmd --prefix frontend run dev -- --host 127.0.0.1 --strictPort
```

Open [the workspace](http://127.0.0.1:5173). Click **Index local PDFs** after replacing files, then select a scheme and search in English, Hindi or Bengali. First CPU ingestion and model loading may take several minutes. Queries stay local. Fixture history below the evidence panel uses separate storage. Keep the servers on loopback. There is no authentication.

[API docs](http://127.0.0.1:8000/docs) include GET /api/health (retrieval mode, index readiness and vector count), GET /api/schemes or /api/ingestion (knowledge status), POST /api/ingestion (synchronous rebuild) and POST /api/retrieve. To exercise the default Vite proxy use a third terminal.

```powershell
Invoke-RestMethod http://127.0.0.1:5173/api/health
Invoke-RestMethod http://127.0.0.1:5173/api/ingestion -Method Post
Invoke-RestMethod http://127.0.0.1:5173/api/retrieve -Method Post -ContentType application/json -Body '{"query":"documents required for online application","scheme_id":"nos","language":"en","top_k":1}'
```

The optional language field is a hint. The same multilingual encoder handles all languages without translation. Queries accept 1–500 trimmed characters and top_k from 1–10. Queries above 512 tokens including the query prefix and special tokens return HTTP 422. Health mode reports real or fixture retrieval. Check index_ready separately before searching.

## Source inventory and recovery

The downloader uses Windows trust verification, skips existing PDFs and records SHA-256, source URL and UTC download time in adjacent JSON files. PDFs and weights stay local. If a download fails, use the linked ministry PDF and save it under data/documents with the exact name below. Compare Get-FileHash with the adjacent JSON before relying on it. A different hash needs new source review. Ingestion drops the old timestamp on mismatch and the UI labels it unverified. To refresh automatically, archive the previous PDF and sidecar outside the folder and rerun the downloader.

| File and official source | Historical coverage | Pages | Chunks |
|---|---|---:|---:|
| [pre.pdf](https://tribal.nic.in/downloads/guidelines/pre-matric/guidelines-Pre-matric-17-Oct-2022.pdf) | Pre-matric, 2021–22 through 2025–26 | 12 | 32 |
| [post.pdf](https://tribal.nic.in/downloads/guidelines/post-matric/Post-matric-guidelines-15032023.pdf) | Post-matric, applicable from April 2022 | 19 | 58 |
| [nos.pdf](https://tribal.nic.in/downloads/guidelines/NOS/RevisedGuidelinesNOS07102022.pdf) | Overseas, 2021–22 through 2025–26 | 11 | 32 |
| [nfs.pdf](https://tribal.nic.in/downloads/guidelines/NFS/GuidelinesFellowshipandScholarship2022.pdf) | Higher education, 2021–22 through 2025–26 | 38 | 121 |

Missing files show MISSING_OFFICIAL_PDF. Invalid files report INVALID_PDF during ingestion. No synthetic fallback enters the real index. The deterministic in-memory generator in backend/tests/test_knowledge.py marks its test content SYNTHETIC_TEST_FIXTURE.

## Design and limits

- Settings use .env.example defaults. The default local SQLite files are artifacts/fixtures.sqlite3 for legacy history and artifacts/fixtures.real.sqlite3 for evidence. The latter owns artifacts/fixtures.real.faiss. Use a distinct model path for every encoder revision and re-ingest after changing it. Use E5-compatible weights with query and passage prefixes. Restart after changing environment settings.
- PyMuPDF records NFC text per physical page. Offsets are zero-based, end-exclusive Unicode positions within that text. Passages are capped at 900 characters and 448 E5 tokens, including the passage prefix and special tokens. Overlap is up to 150 characters. Re-ingest once to replace older character-only indexes. Headings are heuristic. Pages below 30 trimmed characters remain recorded as LOW_TEXT_PAGE and are excluded from search. There is no OCR or manual table-layout validation.
- SQLite maps FAISS rows to content-derived chunk IDs. Changes rebuild the small flat index. A missing or inconsistent index requires re-ingestion. Searches rank normalized vectors by inner product, filter by scheme before taking top-k and validate each returned span. Exact text matching proves traceability only. Similarity is not a factual verdict.
- The real check covers one intent in three languages. It cannot establish retrieval accuracy or linguistic parity. All four schemes come from one ministry. Source review and fresh notifications are needed before using them for any current-cycle research.
