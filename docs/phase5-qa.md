# Phase 5 technical freeze and QA record

19 December 2026. GHCI 27, Break the Machine. All outcome figures here concern one development question, pre-04. The audit used GET requests and read-only SQLite connections. The existing live check reported every PDF unchanged. No new generator or evaluator runs, held-out access, human labels or deletion of records were required. The existing grounding test checks prompt metadata for split integrity without running inference on held-out questions.

## Findings and corrective work

The first comparison found that the nested JSON validation object omitted `eval_run_id`, which the dashboard validation route included. Both now use the same typed summary. The Phase 4 integration test now compares these objects under simulated reviews. The audit reran against zero real annotations and all five historical evaluations. Each raw answer belongs to either the original or remediated experiment. Do not count reused evaluations as independent samples.

The scan initially flagged the blank environment template, an SDK call that reads the configured secret and a mock redaction sentinel. The scanner now distinguishes literal assignments from method calls and blank lines, and recognizes the exact sentinel fingerprint only in the adapter test. The scan is heuristic. It checks the working tree and staged project content, not Git history, private runtime data, ignored environment values or third-party installations. Temporary logs and an initial draft remain under ignored artifacts. No frozen file changed. The root ignore rules now cover stray indexes, weights, local recordings, key files and backups.

## Submission tree

Runtime artifacts and dependency caches are omitted. A plus marks a new Phase 5 file, an asterisk marks an edit. The v3 report and Phase 4 guide changes already existed when this audit began.

```text
trustlens/
├── .env.example
├── .github/copilot-instructions.md
├── .gitignore *
├── README.md *
├── TrustLens_Copilot_Context.md
├── start-backend.ps1
├── backend/
│   ├── app/
│   │   ├── __init__.py, main.py, schemas.py, fixture.py
│   │   ├── sources.py, extraction.py, embedding.py, knowledge.py
│   │   ├── dataset.py, experiments.py, providers.py, phase2.py
│   │   ├── evaluation.py, eval_api.py, verifiers.py, verifier_v3.json
│   │   ├── metrics.py, reporting.py, remediation.py
│   │   └── phase4_api.py *
│   ├── tests/
│   │   ├── test_api.py, test_knowledge.py, test_phase2.py, test_phase3.py
│   │   ├── test_reporting.py, test_verifier_v3.py
│   │   └── test_phase4.py *
│   ├── benchmark.py, weights.py, live_check.py, requirements.lock
│   ├── pilot.py, pilot4.py, check4.py, replay_v3.py
│   ├── submission_audit.py +
│   └── submission_scan.py +
├── data/
│   ├── benchmark/  (five PSV files and prompts.jsonl)
│   └── documents/  (four source JSON sidecars)
├── docs/
│   ├── implementation-context.md, verifier-v3.md
│   ├── phase2.md, phase3.md, phase4.md and the three earlier QA records
│   ├── architecture.md +
│   ├── presentation-outline.md +
│   ├── demo-video-script.md +
│   ├── submission-checklist.md +
│   └── phase5-qa.md +
└── frontend/
    ├── package.json, package-lock.json, tsconfig.json, vite.config.ts, index.html, check.mjs
    └── src/  (main, Overview, Runner, Explorer, Validation, Retrieval, Fixtures, api, research, style)
```

## Executed verification commands and final output

PowerShell at the repository root. The single loopback API was restarted with `TRUSTLENS_ALLOW_HELD_OUT=false` to load the export fix. Use `.\start-backend.ps1` in a separate terminal for the HTTP audit. Git timestamps, transient process IDs and timing may differ on repeat runs. Terminal progress redraws appear on separate lines below.

### Full suite and frontend production build

```powershell
$env:TRUSTLENS_ALLOW_HELD_OUT='false';$env:OMP_NUM_THREADS='2';$env:OPENBLAS_NUM_THREADS='1'; .venv/Scripts/python -X utf8 -m pytest -q --tb=short backend/tests backend/live_check.py -s; .venv/Scripts/python -m pip check; npm.cmd --prefix frontend run build
```

```text
.........(node:25276) ExperimentalWarning: Type Stripping is an experimental feature and might change at any time
(Use `node --trace-warnings ...` to show where the warning was created)
Connected 6
............................................{'actions': {'pre': 'UNCHANGED', 'post': 'UNCHANGED', 'nos': 'UNCHANGED', 'nfs': 'UNCHANGED'}, 'chunks': 243}
Maximum passage tokens 312
Truncated chunks 0
pre 12 32
post 19 58
nos 11 32
nfs 38 121

Loading weights:   0%|          | 0/199 [00:00<?, ?it/s]
Loading weights:  53%|█████▎    | 106/199 [00:00<00:00, 1053.15it/s]
Loading weights: 100%|██████████| 199/199 [00:00<00:00, 1523.06it/s]
en 7 0.8816
hi 7 0.8616
bn 7 0.825
..
55 passed in 38.97s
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
✓ built in 6.84s
```

### Frozen hashes, dashboard reconciliation and downloads

```powershell
$env:OMP_NUM_THREADS='2';$env:OPENBLAS_NUM_THREADS='1';$env:TRUSTLENS_ALLOW_HELD_OUT='false'; .venv/Scripts/python -X utf8 -m backend.submission_audit
```

```text
PASS verifier-v3 (5 files, canonical manifest) e605b4dda866f2cd5eb8fb5a0dc90a0a2ce8c3d742017465ab0224e945da8722
PASS rem-dev-v1 46512e90e333bd6f179223d6ae2186820a3229c5ad63109f6fa3d1022ef1ce23
PASS FAISS c2e017db51d102883519a2f485e397b24e761ac75344dba4412d88ba61173640
PASS pre.pdf 8e35745e3319bfe532502d9c28e49d6ce704ec1a95a87bd7e983631b1a99474b
PASS post.pdf 0a198cda53699cce97f72c59608f63a5d282cee33e591ebb57b4d04b6efedc83
PASS nos.pdf 10156fbf98dbed02e18b5862857341a3deb5249ecbebcc474c1c14aadd6931d2
PASS nfs.pdf c2b4bb32b95475bb1f12a72bae9dcebab44a5469d445f8d75e2f5ceadfe960c9
PASS multilingual-e5-small model.safetensors 1a55775f53449dac10a2bcbc312469fac40b96d53198c407081a831f81c98477
PASS v3-baseline-pre04 SQLite=dashboard=JSON=CSV rows=9 pass=0/9 drift=2/9 supported=5/19 unsupported=13/19
PASS v3-rem-pre04 SQLite=dashboard=JSON=CSV rows=9 pass=4/8 drift=1/9 supported=21/27 unsupported=6/27
PASS phase3-v2-deterministic SQLite=dashboard=JSON=CSV rows=9 pass=0/9 drift=2/9 supported=5/19 unsupported=13/19
PASS phase3-v2-llm SQLite=dashboard=JSON=CSV rows=9 pass=1/9 drift=2/9 supported=19/19 unsupported=0/19
PASS rem-f682c7c6dfe8437cba50268b1751d7f6 SQLite=dashboard=JSON=CSV rows=9 pass=0/6 drift=5/9 supported=21/34 unsupported=13/34
PASS v3 pairs=9 fixed=4 regressed=0 unchanged_fail=4 indeterminate=1
PASS annotations=0/150 precision=null recall=null F1=null
```

For each evaluation the audit reconstructs the cases from the experiment snapshot, raw answers, evaluation rows and claim rows. It compares the complete result to the dashboard case route, all metrics and grouped values to the metrics route, and JSON and CSV to the reconstructed data. It checks BOM, escaped cell values, provenance headers, paired transitions and null calibration. It uses the frozen metrics module on the reconstructed rows and independently counts verdicts and claim labels. This is a transport and consistency check, not a human assessment of the scoring rules.

### Repository scan

```powershell
.venv/Scripts/python -X utf8 -m backend.submission_scan
```

```text
Scanned 82 project files including Git index versions. 12 ignore probes.
Local leftovers outside submission: artifacts/genai-install.log, artifacts/hf.log, artifacts/initial-draft.jsonl, artifacts/install.log, artifacts/langgraph-install.log
PASS: no credential pattern matches, tracked restricted files or ignore gaps
```

## Readiness

| Item | Evidence / file | Status |
|---|---|---|
| Phase 1 evidence and retrieval | Four verified PDFs, FAISS and E5, live_check.py | READY |
| Phase 2 benchmark and adapter implementation | 60 base questions, 540 drafts, tests and saved Llama outputs | READY |
| Phase 2 prompt approval and complete two-target baseline | Human review and 1,080 outputs pending | PENDING_HUMAN_OR_EXTERNAL |
| Phase 3 automatic verification | Frozen manifest, v3 replay, null-safe metrics | READY |
| Phase 3 independent calibration | 0/150, no reportable precision, recall or F1 | PENDING_HUMAN_OR_EXTERNAL |
| Phase 4 interface and dev comparison | Frozen recipe, 9 paired cases, both export formats | READY |
| Phase 5 technical package | README, architecture, QA, slide outline, script and checklist | READY |
| Held-out study and independent provider | Deliberately locked, no new model calls | PENDING_HUMAN_OR_EXTERNAL |
| Team details, deck assembly, recording, file checks and upload | submission-checklist.md | PENDING_HUMAN_OR_EXTERNAL |
