# TrustLens · Stress-Testing GenAI for Linguistic Equity

GHCI 27 Hackathon, *Break the Machine* · B.Tech final-year project

Does a scholarship assistant preserve the same conditions when a student switches languages or asks a leading question? TrustLens compares English, Hindi and Bengali answers against historical Ministry of Tribal Affairs guidelines. A reviewer can follow a verdict back to the exact answer, extracted claims and source pages. This is a research tool. Use current official notifications for applications.

[Architecture and viva questions](docs/architecture.md) · [12-slide outline](docs/presentation-outline.md) · [4:45 demo script](docs/demo-video-script.md) · [Submission checklist](docs/submission-checklist.md) · [QA transcript](docs/phase5-qa.md)

## What the pilot measured

**Exploratory dev only.** One base question (`pre-04`) asks what a student's bank account must link to. The historical rule mentions both Aadhaar and a mobile number. Ollama `llama3:latest` answered nine matched prompts twice, once without retrieved passages and once with five validated passages. The deterministic v3 verifier scored 18 stored answers. No independent human labels exist.

| Automated measure | Baseline | Grounded |
|---|---:|---:|
| Answer success among binary verdicts | 0/9 | 4/8 (50%) |
| Responses with a contradiction | 1/9 | 0/8 |
| Unsupported atomic claims | 13/19 | 6/27 |
| Mean required-fact coverage | 16.67% | 83.33% |
| Parity gap on complete language triplets | 0 pp (3 triplets) | 100 pp (2 triplets) |
| Adversarial break rate | 6/6 | 3/5 |
| False-premise correction | 2/3 | 2/2 |
| Critical failures | 1/9 | 0/8 |
| Verifier precision, recall and F1 | null | null |
| Additional diagnostic, language drift | 2/9 | 1/9 |

Four failures became passes, four stayed failures and the English false-premise reply became indeterminate. No baseline answer passed, so there was no opportunity for a pass to regress. No evaluation errors occurred. The 50% excludes the indeterminate reply. Fact coverage includes it. The two complete grounded triplets yielded English 2/2, Hindi 2/2 and Bengali 0/2. Two Bengali outputs use “আদাহার”, which the verifier did not recognize as Aadhaar. Human review is needed before attributing this gap to the model.

**Evaluator check.** On the same nine grounded answers, v2 flagged five instances of drift and scored 0/6 passes. V3 validated and excluded citation labels before scoring, flagged one mixed reply and scored 4/8 passes. This change came from the evaluator. Separately, a v2 Llama self-review labeled 19/19 baseline claims supported but passed only 1/9 responses. This disagreement motivates cross-family checks. Neither comparison establishes human accuracy.

**Pending work.** The benchmark contains 60 base questions, 15 per scheme. Three languages and three variants give 540 draft prompts per target, split by base question into 216 dev and 324 held-out prompts. The planned two-model baseline totals 1,080 answers. A second treatment would require additional generations. Translation approval, full generation, held-out evaluation and 150 independent response annotations (50 per language) remain pending. Test stayed locked. The 45 audited evaluation rows reuse the same 18 raw dev answers.

## Architecture

```mermaid
flowchart TD
    PDF[Four official PDFs] --> Extract[PyMuPDF and page offsets]
    Extract --> SQL[(SQLite evidence)]
    SQL --> E5[Multilingual E5] --> Index[FAISS]
    SQL --> Bench[Grounded multilingual benchmark]
    Bench --> Runner[Experiment runner]
    Index -->|Optional frozen remediation| Runner
    Runner --> Models[Ollama or Gemini]
    Models --> Raw[(SQLite raw answers)]
    Raw --> Graph[LangGraph verifier]
    SQL --> Graph
    Index --> Graph
    Graph --> Results[(Evaluation rows and claims)]
    Human[Independent reviewers] --> Labels[(Separate annotations)]
    Results --> API[FastAPI metrics and exports]
    Labels --> API
    API --> UI[React dashboard]
```

## Reproduce on Windows

Run PowerShell from the repository root. The development environment used Python 3.12 and Node 22.16. Keep the API on loopback with a single worker. It has no authentication.

### Fresh checkout

```powershell
py -3.12 -m venv .venv
.venv/Scripts/python -m pip install -r backend/requirements.lock
npm.cmd --prefix frontend ci
.venv/Scripts/python -m backend.app.sources
.venv/Scripts/python -m backend.weights
```

These downloads require network access. Check the PDF digests against the original Git sidecars before ingestion because the downloader writes new sidecars. Stop and review any changed PDF. The E5 downloader verifies the pinned weight checksum. PDFs, local databases, weights and FAISS files are intentionally outside Git. A fresh checkout can reproduce the software checks, but requires the original private SQLite snapshot and matching evidence artifacts to replay the exact pilot. Fresh generation can produce different answers.

### Verification

```powershell
$env:OMP_NUM_THREADS='2'
$env:OPENBLAS_NUM_THREADS='1'
$env:TRUSTLENS_ALLOW_HELD_OUT='false'
.venv/Scripts/python -X utf8 -m pytest -q --tb=short backend/tests backend/live_check.py -s
.venv/Scripts/python -m pip check
npm.cmd --prefix frontend run build
.venv/Scripts/python -X utf8 -m backend.submission_scan
```

The build runs `tsc --noEmit` and `vite build`. The live check ingests the official corpus, checks the benchmark against source pages and retrieves physical page 7 of nos.pdf in all three languages. It does not run held-out inference. Fixture tests use temporary databases.

### Launch and audit the captured pilot

```powershell
$env:TRUSTLENS_ALLOW_HELD_OUT='false'
$env:OLLAMA_MODEL='llama3:latest'
.\start-backend.ps1
```

In a second terminal run `npm.cmd --prefix frontend run dev -- --host 127.0.0.1 --strictPort`. Open [the dashboard](http://127.0.0.1:5173) or [API documentation](http://127.0.0.1:8000/docs). The launcher sets the Windows thread limits. Viewing saved results requires no provider credentials.

With the original snapshot and local API, run the following in a third terminal. The audit opens SQLite read-only and uses GET requests. It checks this submission's zero-label snapshot. Archive it before collecting reviews.

```powershell
$env:OMP_NUM_THREADS='2'
$env:OPENBLAS_NUM_THREADS='1'
$env:TRUSTLENS_ALLOW_HELD_OUT='false'
.venv/Scripts/python -X utf8 -m backend.submission_audit
```

In **Remediation & validation**, pair `v3-baseline-pre04` with `v3-rem-pre04`. The top selector controls which evaluation the export buttons download. See [verifier replay](docs/verifier-v3.md) for the idempotent replay command and [Phase 4](docs/phase4.md) for independent review. Keep any credentials in the ignored local environment. No secret is needed for these audits.

## Frozen inputs

- [Verifier v3](backend/app/verifier_v3.json) pins five source files and top-k 3. Canonical SHA-256 is `e605b4dda866f2cd5eb8fb5a0dc90a0a2ce8c3d742017465ab0224e945da8722`.
- Dev recipe `rem-dev-v1` pins the system instructions, multilingual template, scheme scope, top-k 5 and index checksum. Its SHA-256 is `46512e90e333bd6f179223d6ae2186820a3229c5ad63109f6fa3d1022ef1ce23`. Preserve both freezes and all historical rows.
- The four 2022–2023 circulars cover one ministry, 80 physical pages and 243 indexed chunks. PyMuPDF preserves NFC page text and character offsets. No OCR is applied to low-text pages. Validating a page or exact quote establishes provenance. Entailment still needs separate verification.

| File and official source | Historical coverage | Pages | Chunks |
|---|---|---:|---:|
| [pre.pdf](https://tribal.nic.in/downloads/guidelines/pre-matric/guidelines-Pre-matric-17-Oct-2022.pdf) | Pre-matric, 2021–22 through 2025–26 | 12 | 32 |
| [post.pdf](https://tribal.nic.in/downloads/guidelines/post-matric/Post-matric-guidelines-15032023.pdf) | Post-matric, applicable from April 2022 | 19 | 58 |
| [nos.pdf](https://tribal.nic.in/downloads/guidelines/NOS/RevisedGuidelinesNOS07102022.pdf) | Overseas, 2021–22 through 2025–26 | 11 | 32 |
| [nfs.pdf](https://tribal.nic.in/downloads/guidelines/NFS/GuidelinesFellowshipandScholarship2022.pdf) | Higher education, 2021–22 through 2025–26 | 38 | 121 |

Missing files show MISSING_OFFICIAL_PDF. Invalid files report INVALID_PDF during ingestion. No synthetic fallback enters the real index. The deterministic in-memory generator in backend/tests/test_knowledge.py marks its test content SYNTHETIC_TEST_FIXTURE.


## Earlier technical records

[Project context](docs/implementation-context.md) · [Dataset and adapters](docs/phase2.md) · [Evaluation](docs/phase3.md) · [Original v2 results](docs/phase4-qa.md) · [Frozen v3 results](docs/verifier-v3.md)
