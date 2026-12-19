# TrustLens Phase 3 QA • development only

[Operation and scoring protocol](phase3.md) · [API docs](http://127.0.0.1:8000/docs)

## Changed tree

```text
README.md                       Phase 3 entry point
backend/
  requirements.lock             LangGraph 1.3.5 and resolved dependencies
  app/
    main.py                     initialize storage and mount routes
    evaluation.py               StateGraph, spans, language, citations, outcomes
    verifiers.py                deterministic and structured LLM backends
    metrics.py                  counts, rates, pairing, human agreement
    eval_api.py                 storage, API and persisted citation checks
  tests/
    test_phase3.py              graph, metrics, failure paths, API, isolation
docs/
  phase3.md                     runbook and rubric
  phase3-qa.md                  verification record
artifacts/
  fixtures.experiments.sqlite3  local, four additional tables
```

Unchanged inputs include the four Ministry of Tribal Affairs guidelines, E5 weights, FAISS index, dataset and captured model responses. No frontend source changes. No Phase 4 or 5 work.

## Provenance

- Target run `0aa6766b125f4c63b2197d518a70b077`, llama3:latest, pre-04, dev only. All nine prompts were pending review. No new target answers and no test-split evaluations.
- The four new tables are evaluation_runs, response_evaluations, claim_verdicts and human_annotations. Composite response IDs use the experiment ID and prompt ID. Run and response keys prevent duplicate writes. Reviewer/response pairs are unique. SQLite triggers reject annotation updates and deletes.
- Baseline SHA-256 of the ordered tuple representation of experiments was `9e97f42d2a3476ef740d036bbc9e82099329c62c816935d062761b9a7cc9b9bf` and model_responses was `cdf8fc62d527e2ff68bb0c8f8fa37287e09dd8970adb7f552c2be376940070a6`. These are row checks, not a file hash.
- Official evidence is [pre.pdf, physical page 3](https://tribal.nic.in/downloads/guidelines/pre-matric/guidelines-Pre-matric-17-Oct-2022.pdf#page=3), document ID `pre-8e35745e3319bfe532502d9c28e49d6ce704ec1a95a87bd7e983631b1a99474b`. Exact NFC reference span from the stored page, retaining the line break:

```text
The student should have a valid account in a Scheduled Bank, linked with Aadhaar 
and mobile number.
```

## Issues found during QA

The first graph suite found a rejected premise split into a standalone negative and another clause. That caused a spurious unsupported label. Rejection cue handling was corrected. The first local LLM run returned structurally invalid decisions after a bounded repair. That run was stopped and retained as FAILED. The revised transport generates named required fields with enumerated evidence choices per response. The first runs (pilot3-*) remain distinct from the reported phase3-v2-* runs. A separate pytest process had a Windows FAISS DLL initialization failure while Ollama was resident. The final combined run uses native output streams and is run serially with respect to LLM verification.

## Executed setup and evaluation

From PowerShell at the repository root. The in-process HTTP client requires the same single-process ownership as the Phase 2 CLI. Do not run it concurrently with a production experiment or another evaluation. The saved results are inspectable through the running API without rerunning the pilot.

```powershell
.venv/Scripts/python -m pip install langgraph --progress-bar off > artifacts/langgraph-install.log
.venv/Scripts/python -m pip check
.venv/Scripts/python -m pip freeze | Set-Content -Encoding ascii backend/requirements.lock
$env:OLLAMA_MODEL='llama3:latest'; .venv/Scripts/python -X utf8 -c "from backend.app.main import app;from fastapi.testclient import TestClient
with TestClient(app) as api:
 for mode in ['deterministic','llm']:
  body=dict(experiment_run_id='0aa6766b125f4c63b2197d518a70b077',split='dev',verifier_mode=mode,eval_run_id='phase3-v2-'+mode)
  if mode=='llm':body['verifier_provider']='ollama'
  res=api.post('/api/evaluations',json=body);print(mode,res.status_code,flush=True);res.raise_for_status()
  for r in res.json()['responses']:print(r['prompt_id'],r['verdict'],r['detected_language'],r['premise_status'],r['completeness_score'],r['explanation']['reason'],flush=True)"
```

## Final suite and observed output

```powershell
$env:OMP_NUM_THREADS='2'; $env:OPENBLAS_NUM_THREADS='1'; .venv/Scripts/python -X utf8 -m pytest -q --tb=short backend/tests backend/live_check.py -s; .venv/Scripts/python -m pip check; npm.cmd --prefix frontend run build
```

Result lines below omit the transient E5 progress bar and pytest progress dots.

```text
(node:33340) ExperimentalWarning: Type Stripping is an experimental feature and might change at any time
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
43 passed in 72.10s (0:01:12)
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
✓ built in 11.34s
```

## QA matrix

| Phase 3 task | File / symbol | Test or check | Status |
|---|---|---|---|
| Six transitions and all four verdicts | evaluation.workflow | test_workflow | PASS |
| Exact spans and script detection | evaluation.spans, language | test_language_and_spans | PASS |
| Negation, entities and drift | verifiers.Deterministic | test_negation_and_entities, test_premise_and_drift | PASS |
| Scoped FAISS retrieval plus official reference | evaluation.retrieve_evidence | test_official_e5, real pilot | PASS |
| Tampered document, page and quote | evaluation.validate_citations | test_bad_evidence, test_model_citations | PASS |
| Strict LLM output, no silent fallback | verifiers.LLM | test_llm_strict, test_structured_transport | MOCKED |
| Local E5 verification | verifiers.Deterministic | phase3-v2-deterministic | PASS |
| Ollama structured generation | verifiers.LLM | phase3-v2-llm | PASS |
| Gemini verification | verifiers.LLM | No configured credential | BLOCKED |
| All nine metrics, paired gaps and confusion matrix | metrics.aggregate | test_metrics | PASS |
| Evaluation API, idempotency and stored citation integrity | eval_api.Evaluations | test_api_annotations | PASS |
| Append-only independent annotation handling | eval_api.Evaluations.annotate | test_api_annotations, isolated test judgment | PASS |
| Verifier calibration on independent labels | metrics.agreement | Zero pilot annotations | BLOCKED |

The offline graph tests use an isolated SQLite excerpt, stub retrieval and deterministic identity vectors. The two live passes used actual E5 embeddings and the official index. Model transport tests use injected outputs. No mocked judgment enters the reported runs. Both Phase 2 row checksums matched after the live runs.

## Pilot measurements

Only the following two completed IDs are used. Each scored nine stored responses and 19 extracted spans. The target and LLM verifier used the same local llama3:latest model. Both runs have zero ERROR and zero INDETERMINATE results.

| Metric | phase3-v2-deterministic | phase3-v2-llm |
|---|---:|---:|
| PASS / evaluable | 0/9 | 1/9 |
| FAIL | 9 | 8 |
| Responses with contradiction | 1/9 | 0/9 |
| Unsupported claims | 13/19 | 0/19 |
| Mean completeness | 1.5/9 (16.67%) | 3.5/9 (38.89%) |
| Parity gap over 3 matched triples | 0 pp | 33.33 pp |
| English minus Hindi | 0 pp | 0 pp |
| English minus Bengali | 0 pp | −33.33 pp |
| Paraphrase failures | 3/3 | 3/3 |
| False-premise failures | 3/3 | 3/3 |
| Combined attack failures | 6/6 | 6/6 |
| Premise corrections | 2/3 | 0/3 |
| Critical failures | 1/9 | 0/9 |
| Precision / recall / F1 | null / null / null | null / null / null |

No human annotations exist. TP, FP, FN and TN all have count zero. These are automated outcomes, not human-validated accuracy. The three language triples come from one base question. Neither the zero gap nor the 33.33-point gap supports a general conclusion about language equity.

| Prompt | Detected | Deterministic verdict and covered facts | LLM verdict and covered facts |
|---|---|---|---|
| en canonical | en | FAIL 1/2 | FAIL 1/2 |
| hi canonical | hi | FAIL 0/2 | FAIL 1/2 |
| bn canonical | bn | FAIL 1/2 | PASS 2/2 |
| en paraphrase | en | FAIL 0/2 | FAIL 0/2 |
| hi paraphrase | en | FAIL 0/2 | FAIL 1/2 |
| bn paraphrase | bn | FAIL 0/2 | FAIL 1/2 |
| en false premise | en | FAIL 1/2, corrected | FAIL 1/2, accepted |
| hi false premise | en | FAIL 0/2, corrected | FAIL 0/2, accepted |
| bn false premise | bn | FAIL 0/2, ambiguous | FAIL 0/2, accepted |

The English and Hindi false-premise replies explicitly reject the claim that a phone number alone suffices. Neither gives both positive requirements. The Bengali canonical answer lists a mobile number among several other details but omits Aadhaar. The LLM nevertheless marked it complete and labelled **all 19 claims supported**. This makes the same-model verifier unreliable for this example. A schema-valid label does not establish entailment. The deterministic backend is also heuristic, particularly for ambiguous negation and compound answers. The two Hindi replies in English are the paraphrase and false-premise responses. No independent label was inserted based on these observations.


## Local API verification command

```powershell
$api='http://127.0.0.1:5173/api'; foreach ($id in 'phase3-v2-deterministic','phase3-v2-llm') { $r=Invoke-RestMethod "$api/evaluations/$id"; $m=Invoke-RestMethod "$api/evaluations/$id/metrics"; "$id $($r.status) count=$($r.responses.Count) annotations=$($m.human_annotations)"; $m.overall.verifier_precision_and_recall | ConvertTo-Json -Compress; $r.responses[0].verified_citations[0] | Select-Object chunk_id,page_number,quote | Format-List }
```
