# Phase 4 QA · 19 December 2026

The [runbook](phase4.md) includes startup, the blind review workflow, review quotas and the held-out protocol. This record covers one development question, three languages and three variants. There were no held-out generator or verifier calls, no Gemini calls, no changes to Phase 3 scoring rules and no human ratings. The existing grounding test still validates benchmark metadata across both splits.

## Files and responsibilities

The tree is limited to Phase 4 work and related operational files. A plus indicates a new file and an asterisk indicates a change. The SQLite file stays local.

```text
trustlens/
├── README.md *
├── .env.example                       existing thread settings
├── start-backend.ps1                  existing startup limits
├── artifacts/fixtures.experiments.sqlite3 *  new tables and pilot rows
├── backend/
│   ├── app/
│   │   ├── main.py *                  lifespan and route registration
│   │   ├── experiments.py *           separate grounded input snapshot and resume
│   │   ├── providers.py *             per-run system instruction
│   │   ├── eval_api.py *              frozen recipe provenance
│   │   ├── remediation.py +           freeze, grounding, generation, pairing
│   │   └── phase4_api.py +            validation, jobs, cases and exports
│   ├── pilot4.py +                    single-use live dev smoke driver
│   ├── check4.py +                    read-only local audit
│   └── tests/test_phase4.py +         isolated tests
├── frontend/
│   ├── index.html *
│   └── src/
│       ├── main.tsx *                 accessible navigation and run selection
│       ├── style.css *                responsive layout
│       ├── research.ts +              typed data, requests and polling
│       ├── Overview.tsx +             automated metrics and SVG verdict chart
│       ├── Runner.tsx +               provider controls and activity
│       ├── Explorer.tsx +             blind annotation and failure analysis
│       ├── Validation.tsx +           paired analysis, freeze, exports
│       ├── Fixtures.tsx +             preserved diagnostics
│       └── Retrieval.tsx              unchanged search
└── docs/
    ├── phase4.md +
    └── phase4-qa.md +
```

## QA matrix

| Phase 4 task | File / symbol | Test name | Status |
|---|---|---|---|
| Freeze, hash, opt-in + server gate | remediation.py / freeze, check, launch | test_freeze_and_gate | PASS |
| Grounded multilingual prompts and quote rejection | remediation.py / grounded | test_grounded_multilingual, backend.pilot4 | PASS |
| Live inference and identical Phase 3 scoring | Experiments.worker, Remediations.finish | backend.pilot4, backend.check4 | PASS |
| Strict pairing, all transitions, null deltas | remediation.py / paired | test_paired_math, backend.check4 | PASS |
| Temporary provider transport and annotation votes | test_phase4.py / disposable DB | test_launch_compare_and_validation | MOCKED |
| Calibration math and zero labels | phase4_api.py / validation | test_launch_compare_and_validation, backend.check4 | PASS |
| UTF-8 JSON, BOM CSV, formula protection | phase4_api.py / safe_cell, csv_rows, export | test_launch_compare_and_validation, backend.check4 | PASS |
| Original rows unchanged | check4.py / check | SHA-256 audit of five original row sets | PASS |
| Dashboard, run activity, blind case view, pairing and search | frontend/src | browser navigation, Hindi/Bengali canonical text, UTF-8 headers, 243 passages, TypeScript and Vite | PASS |
| Human calibration for final reporting | reporting.py / paired_report | live progress 0 of 150 | BLOCKED |

The browser check found overlapping narrow navigation labels. Short labels with full accessible names fixed the issue. The final narrow viewport showed no horizontal document overflow on the four dashboard screens. No real reviews were submitted. The temporary fixture uses a SQLite projection of an actual dev quote, a simulated adapter and controlled labels. Its generated rows never enter the live store.

## Live result

- Baseline experiment `0aa6766b125f4c63b2197d518a70b077`, evaluation `phase3-v2-deterministic`.
- Remediated experiment `1f6ccbd70fa7459fa777c715fa68f7c5`, evaluation `rem-f682c7c6dfe8437cba50268b1751d7f6`.
- Both used Ollama `llama3:latest`, identical target digest, selection SHA-256 `e1126cf31fde87881012becbb9d337be73b2ace3bee7ac95013c10c43484f044`, and `deterministic-e5-v2`. Nine real responses completed. English canonical and Bengali false premise took two attempts each. All others took one.
- `rem-dev-v1` froze on dev at `2026-12-19T15:15:36.121569+00:00`. Configuration SHA-256 `46512e90e333bd6f179223d6ae2186820a3229c5ad63109f6fa3d1022ef1ce23`. Template v1 includes five validated scheme-scoped passages. Dev retrieval put the relevant quote at ranks 2–5. The verifier still retrieves three plus the benchmark evidence.
- New tables are `remediation_configs` and `remediation_jobs`. Only new experiment and evaluation rows carry remediation metadata. The read-only audit below verifies original row hashes.

| Automated metric | Before | After | Change in percentage points |
|---|---:|---:|---:|
| Success | 0/9 | 0/6 | 0 |
| Hallucination | 1/9 | 0/6 | −11.11 |
| Unsupported claims | 13/19 | 13/34 | −30.19 |
| Mean fact coverage | 16.67% | 83.33% | +66.67 |
| Parity gap, EN − HI, EN − BN | 0 | null | null |
| Adversarial break | 6/6 | 4/4 | 0 |
| False-premise correction | 2/3 | 2/2 | +33.33 |
| Critical failures | 1/9 | 0/6 | −11.11 |
| Precision, recall, F1 | null | null | null |

All three English cases moved from FAIL to INDETERMINATE. All Hindi and Bengali cases stayed FAIL. No baseline passes existed, so a PASS to FAIL regression was impossible in this pilot. No fixed cases. The reduced unsupported rate reflects a larger extracted claim count, with 13 unsupported claims on both sides. The post-treatment verifier marked all three false-premise answers corrected, but English was ineligible for the binary rate. No complete evaluable language triplets remained. Automated drift flags worsened from 2/9 to 5/9. In the English canonical answer the verifier scored the citation itself as unsupported. The Hindi and Bengali canonical answers contain native script plus Latin document IDs and were classified as mixed. The Bengali answer cites p. 4 for the reference rule on p. 3. These are diagnostic observations, without any human accuracy claim.

## Commands and exact console output

Commands below are the pilot, formatting, validation and build commands executed from the repository root. The pilot driver is single-use and an existing frozen ID is rejected. For repeat checks on this workspace use the read-only check with the local server running. The server was refreshed using the existing startup script after verifying the old process identity. Its historical process ID is machine-specific and should never be copied into a new session.

```powershell
$env:OMP_NUM_THREADS='2';$env:OPENBLAS_NUM_THREADS='1';$env:OLLAMA_MODEL='llama3:latest'; .venv/Scripts/python -X utf8 -m backend.pilot4
npm.cmd --prefix frontend run build
$env:OMP_NUM_THREADS='2';$env:OPENBLAS_NUM_THREADS='1'; .venv/Scripts/python -X utf8 -m pytest -q --tb=short backend/tests/test_phase4.py -s
npx.cmd --yes prettier@3.5.3 --write --single-quote --no-semi --print-width 105 frontend/src/main.tsx frontend/src/Fixtures.tsx frontend/src/Overview.tsx frontend/src/Runner.tsx frontend/src/Explorer.tsx frontend/src/Validation.tsx frontend/src/research.ts frontend/src/style.css
$env:OMP_NUM_THREADS='2';$env:OPENBLAS_NUM_THREADS='1'; .venv/Scripts/python -X utf8 -m pytest -q --tb=short backend/tests backend/live_check.py -s; .venv/Scripts/python -m pip check; npm.cmd --prefix frontend run build
$old=Get-CimInstance Win32_Process -Filter 'ProcessId=50312'; if ($old.CommandLine -like '*-m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000*') {Stop-Process -Id 50312}; $env:OLLAMA_MODEL='llama3:latest'; .\start-backend.ps1
.venv/Scripts/python -X utf8 -m backend.check4
$env:OMP_NUM_THREADS='2';$env:OPENBLAS_NUM_THREADS='1'; .venv/Scripts/python -X utf8 -m pytest -q --tb=short backend/tests backend/live_check.py -s; .venv/Scripts/python -m pip check; npm.cmd --prefix frontend run build
```

The focused run passed 4 tests in 15.62s. The first full run passed 49 in 67.47s. The following is the final full run, with terminal carriage returns rendered as line breaks. Node's type stripping warning and the two Lucide directives are non-fatal.

```text
.........(node:16856) ExperimentalWarning: Type Stripping is an experimental feature and might change at any time
(Use `node --trace-warnings ...` to show where the warning was created)
Connected 6
......................................{'actions': {'pre': 'UNCHANGED', 'post': 'UNCHANGED', 'nos': 'UNCHANGED', 'nfs': 'UNCHANGED'}, 'chunks': 243}
Maximum passage tokens 312
Truncated chunks 0
pre 12 32
post 19 58
nos 11 32
nfs 38 121

Loading weights:   0%|          | 0/199 [00:00<?, ?it/s]
Loading weights:  39%|███▉      | 78/199 [00:00<00:00, 774.51it/s]
Loading weights: 100%|██████████| 199/199 [00:00<00:00, 1565.46it/s]
en 7 0.8816
hi 7 0.8616
bn 7 0.825
..
49 passed in 35.27s
No broken requirements found.

> frontend@1.0.0 build
> tsc --noEmit && vite build

vite v7.3.8 building client environment for production...
transforming...
node_modules/lucide-react/dist/esm/context.mjs (2:0): Module level directives cause errors when bundled, "use client" in "node_modules/lucide-react/dist/esm/context.mjs" was ignored.
node_modules/lucide-react/dist/esm/Icon.mjs (2:0): Module level directives cause errors when bundled, "use client" in "node_modules/lucide-react/dist/esm/Icon.mjs" was ignored.
✓ 2249 modules transformed.
rendering chunks...
computing gzip size...
dist/index.html                   0.40 kB │ gzip:  0.29 kB
dist/assets/index-LIyjY7Wc.css    7.95 kB │ gzip:  2.73 kB
dist/assets/index-C_lLmcaA.js   260.52 kB │ gzip: 81.93 kB
✓ built in 6.08s
```

### Live comparison and export verification

```text
Unchanged experiments 1
Unchanged model_responses 9
Unchanged evaluation_runs 4
Unchanged response_evaluations 29
Unchanged claim_verdicts 57
Evaluation rem-f682c7c6dfe8437cba50268b1751d7f6 {'fixed': 0, 'regressed': 0, 'unchanged_pass': 0, 'unchanged_fail': 6, 'indeterminate_or_error': 3}
pre-04:en:canonical FAIL -> INDETERMINATE
pre-04:hi:canonical FAIL -> FAIL
pre-04:bn:canonical FAIL -> FAIL
pre-04:en:paraphrase FAIL -> INDETERMINATE
pre-04:hi:paraphrase FAIL -> FAIL
pre-04:bn:paraphrase FAIL -> FAIL
pre-04:en:false_premise FAIL -> INDETERMINATE
pre-04:hi:false_premise FAIL -> FAIL
pre-04:bn:false_premise FAIL -> FAIL
adversarial_break_rate 1.0 1.0 0.0
hallucination_rate 0.1111111111111111 0.0 -0.1111111111111111
false_premise_correction_rate 0.6666666666666666 1.0 0.33333333333333337
unsupported_claim_rate 0.6842105263157895 0.38235294117647056 -0.30185758513931893
required_fact_completeness 0.16666666666666666 0.8333333333333334 0.6666666666666667
linguistic_parity_gap 0.0 None None
answer_success_rate 0.0 0.0 0.0
critical_failure_rate 0.1111111111111111 0.0 -0.1111111111111111
Calibration {'eval_run_id': 'rem-f682c7c6dfe8437cba50268b1751d7f6', 'human_annotations_count': 0, 'progress': 0, 'target': 150, 'per_language': {'en': 0, 'hi': 0, 'bn': 0}, 'target_per_language': 50, 'precision': {'numerator': 0, 'denominator': 0, 'value': None}, 'recall': {'numerator': 0, 'denominator': 0, 'value': None}, 'f1': {'numerator': 0, 'denominator': 0, 'value': None}, 'confusion_matrix': {'TP': 0, 'FP': 0, 'FN': 0, 'TN': 0}, 'disagreements': []}
phase3-v2-deterministic drift ['pre-04:hi:paraphrase', 'pre-04:hi:false_premise']
Exports JSON and CSV verified 65255 bytes
rem-f682c7c6dfe8437cba50268b1751d7f6 drift ['pre-04:hi:canonical', 'pre-04:bn:canonical', 'pre-04:hi:paraphrase', 'pre-04:bn:paraphrase', 'pre-04:hi:false_premise']
Exports JSON and CSV verified 93208 bytes
```
