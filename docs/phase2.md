# Phase 2 • Dataset and target model execution

From the repository root use PowerShell, Python 3.12 and Node 22.16. Follow the [Phase 1 setup](../README.md) first for the PDFs and E5. Keep the local development API bound to loopback. It has no authentication. Use **one Uvicorn worker** and one process per experiments database.

## Local checks

```powershell
.venv/Scripts/python -m pip install -r backend/requirements.lock
npm.cmd --prefix frontend ci
.venv/Scripts/python -X utf8 -m pytest -q --tb=short
.venv/Scripts/python -X utf8 -m pytest -q --tb=short backend/tests backend/live_check.py -s
.venv/Scripts/python -X utf8 -m backend.benchmark
.venv/Scripts/python -m pip check
npm.cmd --prefix frontend run build
```

The standalone suite uses the checked-in dataset, isolated temporary databases and mocked target transports. The combined suite also ingests or reopens the real index, tokenizes every passage, retrieves evidence, reconstructs all prompts from the source PDFs and verifies every citation against the Phase 1 SQLite pages. Neither suite submits benchmark prompts to external services.

## Dataset provenance

The four pipe-delimited files in data/benchmark have one record per question. Their columns contain the physical page and zero-based normalized sentence range (inclusive), three question strings, an English rendering of the localized intent, semicolon-delimited required facts and three deliberately incorrect claims. The fifth file, paraphrases.psv, contains alternative Hindi and Bengali questions by base ID. English alternatives use the English rendering. The builder maps selected sentences back to the original page character ranges, preserving whitespace. The generated JSONL repeats the reference metadata on each prompt to make filtering self-contained.

- IDs follow scheme-number:language:variant. Python's seeded random sampler (27) assigns six base questions per scheme to dev and nine to test. All variants stay together. The stored split and the selection hash in each experiment make the selected cases auditable.
- Machine-authored wording requires human review. The English back-renderings are aligned glosses of the Hindi/Bengali intent and claim, shared across equivalent translations. They are not an independent blind back-translation by a second translator. The two E5 cosine fields compare the corresponding English prompt with the localized question and with its English gloss. Both sides use the E5 query prefix for symmetric comparison. The common scheme title is excluded. Similarity cannot establish equivalence, particularly for negation and numeric values.
- The full 540-row file ships with the project. To recreate in a **new work area without prompts.jsonl**, ingest the same PDFs then run `.venv/Scripts/python -X utf8 -m backend.benchmark --create`. This refuses to replace an existing file. Without --create the command performs validation. Do not change base sources or splits beneath existing reviews.
- The reviewed overlay and experiments live in artifacts/fixtures.experiments.sqlite3 by default. Preserve this file with the matching dataset. Reviews append a timestamped event with a pseudonymous reviewer ID and optional notes. An edited question clears machine similarity and back-rendering fields. Human reviewers must check scheme, version, numbers, negation, quotation, expected facts and intent. False premises must retain the registered claim. Use NEEDS_REVISION for a defective claim or source.
- The sources are historical. Exact span checks verify provenance but do not certify that a reference answer is complete. No eligibility decision, correctness verdict or parity score is produced.

## Model configuration

Use a model ID actually available in your Gemini account. The [Gemini models page](https://ai.google.dev/gemini-api/docs/models) and [Ollama library](https://ollama.com/library/llama3) are starting points. The following uses PowerShell 7. Launch Ollama Desktop first or run `ollama serve` in a separate terminal if it is not already serving.

```powershell
ollama list
# Only needed if the tag is absent
ollama pull llama3:latest
$env:OLLAMA_BASE_URL='http://127.0.0.1:11434'
$env:OLLAMA_MODEL='llama3:latest'
$env:GEMINI_API_KEY=Read-Host 'Gemini API key' -MaskInput
$env:GEMINI_MODEL='gemini-3.5-flash-lite'
.\start-backend.ps1
```

Environment values must be set in the terminal launching Uvicorn. Alternatively use the ignored .env from .env.example. Keep credentials server-side. A Gemini run sends the public prompt and baseline system instruction to Google. A local Ollama run uses /api/chat on loopback. The availability check only fetches model metadata. A successful probe does not guarantee generation quota.

## Review and pilot

Use a second PowerShell terminal. [OpenAPI](http://127.0.0.1:8000/docs) lists the filters and typed request and response shapes.

```powershell
$api='http://127.0.0.1:8000/api'
Invoke-RestMethod "$api/models/status"
Invoke-RestMethod "$api/dataset/summary"
$items=Invoke-RestMethod "$api/dataset/questions?scheme_id=pre&language=hi&variant=canonical&split=dev&review_status=PENDING_HUMAN_REVIEW"
$items[0] | Format-List
```

After actually reviewing a record, set its status manually. Optional edited_text replaces the entire question including the scheme title. Retain the historical version.

```powershell
$id=$items[0].prompt_id
$review=@{review_status=(Read-Host 'APPROVED or NEEDS_REVISION');reviewer=(Read-Host 'Reviewer ID');notes=(Read-Host 'Notes')} | ConvertTo-Json
Invoke-RestMethod "$api/dataset/prompts/$id/review" -Method Patch -ContentType 'application/json; charset=utf-8' -Body $review
```

A pilot may use pending development prompts only up to nine at a time. Records needing revision are blocked. The following selects the first nine development rows of pre (pre-04). Use only ready models. A selected unavailable provider rejects the request before any jobs are queued.

```powershell
$body=@{models=@('ollama');split='dev';scheme_id='pre';pilot=$true;limit=9} | ConvertTo-Json
$pilot=Invoke-RestMethod "$api/experiments" -Method Post -ContentType application/json -Body $body
$id=$pilot.run_ids[0]
Invoke-RestMethod "$api/experiments/$id"
```

For the same Gemini pilot replace 'ollama' with 'gemini'. As an alternative to running Uvicorn, with the server stopped, the synchronous CLI calls the same application endpoints using TestClient. Run `.venv/Scripts/python -X utf8 -m backend.pilot ollama` or `.venv/Scripts/python -X utf8 -m backend.pilot gemini`. Do not run a second app instance while another owns the database. Startup marks interrupted jobs FAILED for explicit resume.

## Separate development and held-out sessions

Use [Gemini 3.5 Flash-Lite](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite) after confirming account access and budget. The local llama3 pilot averaged 24.20 seconds per prompt over one base question. Allow about 87 minutes for 216 dev prompts and 131 minutes for 324 test prompts on Ollama alone. Reserve extra time for variable output length, retries and model loading. The single worker queues providers sequentially.

During Phase 3 verifier development and Phase 4 remediation design inspect only dev results. By default the API hides test runs and rejects test launch, detail, cancellation and resume. The question bank and human review tools remain available for independent dataset review. Use split=dev when selecting design examples. The lock is a workflow safeguard, not access control over local files.

Run one provider and split per session. Record the returned run ID. If interrupted, resume that ID instead of submitting the same selection again. Repeat with the other provider once ready.

```powershell
$api='http://127.0.0.1:8000/api'
$split='dev'
$provider='ollama'
$items=Invoke-RestMethod "$api/dataset/questions?split=$split&review_status=APPROVED"
$expected=if ($split -eq 'dev') {216} else {324}
if ($items.Count -ne $expected) { throw 'Complete review for this split first' }
$providers=Invoke-RestMethod "$api/models/status"
if (!$providers.$provider.ready) { throw 'Provider unavailable' }
$body=@{models=@($provider);split=$split;pilot=$false;limit=$expected} | ConvertTo-Json
$id=(Invoke-RestMethod "$api/experiments" -Method Post -ContentType application/json -Body $body).run_ids[0]
$id
```

Only after freezing the verifier, prompts, retrieval settings and remediation, start a separate final evaluation session. Stop the idle server and set `$env:TRUSTLENS_ALLOW_HELD_OUT='true'` in the server terminal before restarting Uvicorn. Run the block above with `$split='test'`. After the final session remove the override with `Remove-Item Env:TRUSTLENS_ALLOW_HELD_OUT` and restart. Do not tune against held-out outputs.

To inspect, cancel or resume a selected job use the relevant commands below. Cancellation stops further dispatch. A request already in flight may finish and be saved. Wait for it to drain before resuming. Resume uses the stored prompt snapshot, skips all successes and accumulates attempts for failed rows. Starting a new experiment instead creates an independent run.

```powershell
$id=Read-Host 'Run ID'
(Invoke-RestMethod "$api/experiments/$id").responses
Invoke-RestMethod "$api/experiments/$id/cancel" -Method Post
Invoke-RestMethod "$api/experiments/$id/resume" -Method Post
```
