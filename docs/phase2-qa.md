# Phase 2 QA record • 19 December 2026

## Scope

The source corpus and E5 index remained unchanged. Phase 2 adds the dataset, an append-only review history, provider adapters and a single-worker queue. No evaluation, claim extraction, scoring, remediation or dashboard was added. The [runbook](phase2.md) includes exact setup, review and full-run commands. The full 1,080-response job was not run.

## Tree after implementation

```text
trustlens/
  .env.example                                updated
  .gitignore
  .github/copilot-instructions.md
  README.md                                   updated
  TrustLens_Copilot_Context.md
  docs/
    implementation-context.md
    phase2.md                                 new
    phase2-qa.md                              new
  backend/
    requirements.lock                         updated
    benchmark.py                              new • source builder and validator
    pilot.py                                  new • single-provider pilot CLI
    live_check.py                             updated • truncation and grounding checks
    weights.py
    app/
      dataset.py                              new • schema, grouping and validation
      experiments.py                          new • review history, queue and snapshots
      phase2.py                               new • HTTP routes and response types
      providers.py                            new • common interface and providers
      main.py                                 updated • lifecycle, configuration and PATCH
      embedding.py  extraction.py  fixture.py  knowledge.py  schemas.py  sources.py
    tests/
      test_api.py  test_knowledge.py
      test_phase2.py                          new
  data/
    benchmark/                                new
      pre.psv  post.psv  nos.psv  nfs.psv  paraphrases.psv  prompts.jsonl
    documents/
      pre.json  post.json  nos.json  nfs.json
      pre.pdf   post.pdf   nos.pdf   nfs.pdf   local
  frontend/                                   unchanged in Phase 2
    package.json  package-lock.json  tsconfig.json  vite.config.ts
    check.mjs  index.html
    src/  api.ts  main.tsx  Retrieval.tsx  style.css
  artifacts/                                  local, generated files omitted
    e5/  fixtures.sqlite3  fixtures.real.sqlite3  fixtures.real.faiss
    fixtures.experiments.sqlite3               new • pilot and review storage
```

## Commands executed

PowerShell from the root. First build only, with no existing prompts.jsonl. A sentence-end indexing error in the draft builder was fixed before the first successful generation. After refining paraphrases, the initial all-pending draft was archived under artifacts/initial-draft.jsonl and the builder was rerun. No existing review or experiment was replaced.

```powershell
.venv/Scripts/python -m pip install google-genai --progress-bar off > artifacts/genai-install.log
.venv/Scripts/python -m pip freeze | Set-Content -Encoding ascii backend/requirements.lock
.venv/Scripts/python -X utf8 -m backend.benchmark --create
$env:OLLAMA_MODEL='llama3:latest'; .venv/Scripts/python -X utf8 -m backend.pilot ollama
.venv/Scripts/python -X utf8 -m backend.benchmark; .venv/Scripts/python -X utf8 -m pytest -q --tb=short; .venv/Scripts/python -X utf8 -m pytest -q --tb=short backend/tests backend/live_check.py -s; .venv/Scripts/python -m pip check; npm.cmd --prefix frontend run build
```

The installed model was already available. Only the nine local development calls were dispatched. For the final live API smoke check the backend was restarted with OLLAMA_MODEL set in its process.

```powershell
$env:OLLAMA_MODEL='llama3:latest'; .venv/Scripts/python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
# Separate terminal
$api='http://127.0.0.1:5173/api'; Invoke-RestMethod "$api/health"; Invoke-RestMethod "$api/dataset/summary" | ConvertTo-Json; Invoke-RestMethod "$api/models/status" | ConvertTo-Json; $job=Invoke-RestMethod "$api/experiments/0aa6766b125f4c63b2197d518a70b077"; $job | Select-Object status,provider,model,total,succeeded,errors,is_mock | Format-List
```

## Final output

The following preserves final result lines. Dynamic progress bars are omitted.

```text
{'base_questions': 60, 'prompts': 540, 'scheme_id': {'pre': 135, 'post': 135, 'nos': 135, 'nfs': 135}, 'language': {'en': 180, 'hi': 180, 'bn': 180}, 'variant': {'canonical': 180, 'paraphrase': 180, 'false_premise': 180}, 'split': {'test': 324, 'dev': 216}, 'review_status': {'PENDING_HUMAN_REVIEW': 540}}
28 passed in 17.68s
(node:47392) ExperimentalWarning: Type Stripping is an experimental feature and might change at any time
(Use `node --trace-warnings ...` to show where the warning was created)
Connected 6
{'actions': {'pre': 'UNCHANGED', 'post': 'UNCHANGED', 'nos': 'UNCHANGED', 'nfs': 'UNCHANGED'}, 'chunks': 243}
Maximum passage tokens 312
Truncated chunks 0
pre 12 32
post 19 58
nos 11 32
nfs 38 121
en 7 0.8816
hi 7 0.8616
bn 7 0.825
30 passed in 40.18s
No broken requirements found.

> frontend@1.0.0 build
> tsc --noEmit && vite build

vite v7.3.8 building client environment for production...
transforming...
node_modules/lucide-react/dist/esm/context.mjs (2:0): Module level directives cause errors when bundled, "use client" in "node_modules/lucide-react/dist/esm/context.mjs" was ignored.
node_modules/lucide-react/dist/esm/Icon.mjs (2:0): Module level directives cause errors when bundled, "use client" in "node_modules/lucide-react/dist/esm/Icon.mjs" was ignored.
✓ 2243 modules transformed.
rendering chunks...
computing gzip size...
dist/index.html                   0.40 kB │ gzip:  0.29 kB
dist/assets/index-BC4iOWPo.css    3.52 kB │ gzip:  1.37 kB
dist/assets/index-DwpARDDE.js   234.27 kB │ gzip: 74.12 kB
✓ built in 7.08s
```

Connected 6 refers to the isolated connectivity test. The live health response through Vite reported real mode, index_ready true and 243 vectors.

## Pilot evidence

Run 0aa6766b125f4c63b2197d518a70b077 was persisted with is_mock false on all nine responses and the experiment. Model llama3:latest digest 365c0bd3c000a25d28ddbf732fe1c6add414de7275464c4e4d1c3b5fcb5d8ad1. The nine prompt strings matched the final dataset byte-for-byte. The database recorded 9 attempts, 1,112 input tokens and 614 output tokens. Output columns below are prompt ID, error code, latency in milliseconds and output tokens.

```text
COMPLETED 9 0
pre-04:en:canonical None 25563 16
pre-04:hi:canonical None 11140 35
pre-04:bn:canonical None 55281 200
pre-04:en:paraphrase None 10625 43
pre-04:hi:paraphrase None 9734 25
pre-04:bn:paraphrase None 38094 101
pre-04:en:false_premise None 13406 37
pre-04:hi:false_premise None 14235 34
pre-04:bn:false_premise None 39687 123
```

Completion measures successful transport and persistence only. Some Hindi prompts received English text. No correctness label was assigned. Both Gemini settings were absent. No Gemini generation, external fallback, or model substitution took place.

## QA matrix

| Phase 2 task | File / symbol | Test or check | Status |
|---|---|---|---|
| Prefixes and token budget | embedding.py, extraction.py | test_prefixes_and_query_budget, test_official_e5 | PASS |
| Real index health | main.py | test_official_e5, Vite check | PASS |
| Counts and grouping | dataset.py | test_dataset, test_grounding | PASS |
| PDF and SQLite page grounding | benchmark.py, validate | test_grounding | PASS |
| E5 paired and English gloss similarities | benchmark.py | --create, test_grounding | PASS |
| Human review endpoint | Experiments.review | test_review | PASS |
| Gemini and Ollama fault handling, retries and redaction | providers.py | test_adapters | MOCKED |
| Unavailable model and network probe | Ollama.probe | test_provider_status | MOCKED |
| Cancel, failure persistence, isolation and resume | Experiments.worker | test_runner | MOCKED |
| Recovery and filtered selection | Experiments.start, launch | test_recovery_and_filters | MOCKED |
| Ollama dispatch and persistence | pilot.py | pre-04, Vite check | PASS |
| Live Gemini pilot | Gemini.probe | GET /api/models/status | BLOCKED |
| Human approval and full run | Experiments.launch | GET /api/dataset/summary | BLOCKED |
| TypeScript and frontend build | frontend/package.json | npm run build | PASS |

All 540 records remain PENDING_HUMAN_REVIEW including 360 Hindi/Bengali records and 180 false premises. The intersection contains 120 records. English back-renderings are machine-authored aligned glosses, not independent human validation. The tests used a separate database for review and mock jobs.
