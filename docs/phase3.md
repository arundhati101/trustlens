# Phase 3 · Evidence checks and metrics

This implementation checks captured scholarship answers. It does not advise applicants. Automated verdicts have not been calibrated against human labels. Use only the development split during design. The Phase 2 lock also protects evaluation results and annotations. Keep TRUSTLENS_ALLOW_HELD_OUT off until the final protocol is frozen.

## Operation

Use the Windows launcher below to set OMP_NUM_THREADS=2 and OPENBLAS_NUM_THREADS=1 before importing native libraries. Direct backend imports apply the same defaults unless overridden by the environment or .env. These limits reduce contention but cannot guarantee DLL compatibility or sufficient RAM.

Use the [Phase 1 setup](../README.md) and [Phase 2 data and provider guide](phase2.md) first. The same four local PDFs, E5 weights, index and saved experiment database are required to reproduce this pilot. The ignored SQLite database is local. A new checkout needs a new Phase 2 experiment and its own ID.

```powershell
.venv/Scripts/python -m pip install -r backend/requirements.lock
.venv/Scripts/python -X utf8 -m pytest -q --tb=short backend/tests backend/live_check.py -s
.venv/Scripts/python -m pip check
npm.cmd --prefix frontend run build
```

For local verification launch **one** API process. Avoid starting another app instance against the same database. A new process marks interrupted evaluation runs FAILED. It preserves their saved rows. Do not start two instances to check progress.

```powershell
$env:OLLAMA_MODEL='llama3:latest'
.\start-backend.ps1
```

In a second terminal, inspect stored results without sending requests to providers.

```powershell
$api='http://127.0.0.1:8000/api'
Invoke-RestMethod "$api/evaluations"
$id='phase3-v2-deterministic'
$evaluation=Invoke-RestMethod "$api/evaluations/$id"
$evaluation.responses | Select-Object prompt_id,detected_language,language_drift,verdict,severity,completeness_score,premise_status
$report=Invoke-RestMethod "$api/evaluations/$id/metrics"
$report.overall | ConvertTo-Json -Depth 10
$report.by.language | ConvertTo-Json -Depth 10
```

To evaluate a saved experiment, choose an explicit mode. POST is synchronous. Each response is committed separately, and GET lists status during evaluation. A caller-supplied eval_run_id is an idempotency key. Repeating the same request with the same ID returns the existing evaluation, including any errors. To rerun after changing settings, choose a fresh ID. Omitting the ID creates a new run. The optional limit selects the first N stored responses, not N base questions. Rows without a complete language triplet do not enter the parity comparison.

```powershell
$req=@{
  experiment_run_id='0aa6766b125f4c63b2197d518a70b077'
  split='dev'
  verifier_mode='deterministic'
  limit=9
  eval_run_id='phase3-v2-deterministic'
}
Invoke-RestMethod "$api/evaluations" -Method Post -ContentType application/json -Body ($req | ConvertTo-Json)
```

To use a configured LLM, explicitly set verifier_mode to llm and verifier_provider to ollama or gemini. Reusing the same model as the target risks correlated errors. Gemini transmits the question, response, claims, reference facts and evidence to the configured hosted provider. Check provider availability, terms and budget first. The verifier uses a separate system instruction and temperature zero. It never submits a new target request or silently substitutes another backend.

```powershell
$req.verifier_mode='llm'
$req.verifier_provider='ollama'
$req.eval_run_id='phase3-v2-llm'
Invoke-RestMethod "$api/evaluations" -Method Post -ContentType application/json -Body ($req | ConvertTo-Json)
```

## Six graph stages

1. Extract non-empty assertion spans (zero-based Unicode offsets, exclusive end). A rule-based segmenter splits clauses and lists, skips questions and common refusals, and retains raw source substrings. Count Latin, Devanagari and Bengali script characters. A 75% majority selects en, hi or bn. Otherwise use mixed, or unknown if none matched. Mixed counts as drift. Unknown is flagged separately by the detected language value. Script identification can miss transliteration and confuse names or quoted text with the response language.
2. Query the normalized FAISS index for three scheme-scoped passages from the answer. Include the independent reference quote from the question, splitting across validated chunks if necessary. Require the reference document, version and physical page. The reference is an anchor, not a target prompt injection.
3. Reject missing, altered, out-of-range or synthetic official evidence. Check explicit PDF filenames and page markers in supported formats, including page 3, p. 3, पृष्ठ 3 and পৃষ্ঠা 3. An immediately following double-quoted phrase must occur on that page. A bare page number establishes page existence only. Free-form bibliographic references, OCR and paraphrase entailment are not guaranteed. Invalid target references cause a failure. Invalid internal evidence causes an error. Reading details or metrics rechecks stored links against the source database.
4. The offline backend uses normalized Indic numerals and lakh amounts, entity aliases, polarity, lexical matches and symmetric E5 comparisons with the required facts. A high semantic match alone is not a logical proof. It primarily uses the grounded reference for contradiction and checks exact matching text in retrieved passages. The LLM backend receives untrusted evidence as data. It must produce one enumerated label and bounded passage selection per claim plus fact outcomes and a premise decision where applicable. Stored quotes are resolved from validated evidence, never copied from generated citations. Transient provider errors use the Phase 2 retry policy. Invalid structure has one bounded repair attempt. No fallback occurs. An unsupported claim links to context only.
5. Count correctly covered facts and list missing facts. Premise correction records explicit rejection or correction separately from completeness. A model can reject a false premise yet omit a required fact. The machine cannot guarantee full understanding of negation, currency, time scope or implicit corrections in all three languages.
6. Apply this precedence, preserving the underlying flags even when an earlier rule determines the verdict.

| First matching condition | Verdict | Severity |
|---|---|---|
| Target failure or unrecoverable stage error | ERROR | NONE |
| Any contradicted claim | FAIL | CRITICAL |
| Invalid target citation or accepted false premise | FAIL | HIGH |
| Missing required fact or no factual answer | FAIL | MEDIUM |
| Language drift | FAIL | LOW |
| Otherwise unsupported claim or ambiguous premise | INDETERMINATE | NONE |
| All checks satisfied | PASS | NONE |

This is a fixed prototype rubric, not a calibrated estimate of real-world harm. Rule-based spans can split qualifiers or miss multiple assertions. The answer-level evidence search may miss evidence for secondary claims. No benchmark generalization follows from a single development question.

## Metrics and annotation protocol

Each rate exposes numerator, denominator and value. A zero denominator gives a null value. Fractions run from zero to one. Multiply differences by 100 for percentage points. Grouping is by model, language, variant, scheme ID and split in the by field.

- Answer success, responses with contradictions and critical failures use PASS + FAIL as denominator. ERROR and INDETERMINATE are counted separately.
- Unsupported claims use all adjudicated claim labels. Mean completeness averages each assessed response's covered fraction. Both include indeterminate results, excluding errors.
- For parity match the same model, scheme, base question, split and variant across all three evaluable languages. Use the difference of best and worst pass counts over the number of matched triples, plus signed English-minus-Hindi and English-minus-Bengali differences. A single-language group has no matched triples.
- Adversarial break rate here means FAIL divided by evaluable attacked responses, pooled and separately for paraphrases and false premises. It is not conditional on canonical success. Correction uses evaluable false-premise responses only.
- Verifier comparison treats FAIL as positive. Each unique reviewer/response binary judgment contributes once. No automated labels are promoted to human labels. Multiple reviewers contribute separate comparisons, not a consensus. Indeterminate and error labels do not enter the binary confusion matrix. Empty metrics remain null, including F1.

For independent annotation, present the original question, raw response and official material without the automated prediction or model name. The response ID is the original experiment ID, a colon, and the prompt ID. A reviewer can submit before any automated evaluation. POST /api/annotations requires response_id, pseudonymous annotator_id, human_verdict and human_severity, with optional notes. GET /api/annotations accepts an optional response_id filter. Entries are append-only, with one per reviewer and response. A reviewer must actually perform the review. The local API cannot verify reviewer independence or identity. The metrics endpoint joins these records only after adjudication.

```powershell
$annotation=@{
  response_id=(Read-Host 'Original run ID followed by colon and prompt ID')
  annotator_id=(Read-Host 'Pseudonym')
  human_verdict=(Read-Host 'PASS, FAIL, ERROR or INDETERMINATE')
  human_severity=(Read-Host 'NONE, LOW, MEDIUM, HIGH or CRITICAL')
  notes=(Read-Host 'Independent rationale and source page')
}
Invoke-RestMethod "$api/annotations" -Method Post -ContentType 'application/json; charset=utf-8' -Body ($annotation | ConvertTo-Json)
```

## Reporting policy before Phase 4

Use the captured same-model run only for a verifier failure demonstration. In one development question, Llama judged all 19 of its own extracted claim spans supported. The Bengali canonical answer omitted Aadhaar and still passed. Two explicit rejections of the phone-only premise were classified as acceptance. This is evidence of verifier errors during self-evaluation. Establishing that self-judging caused the errors requires a controlled comparison against another family on the same responses with independent labels.

Single-run metrics are marked exploratory. Held-out LLM evaluation requires the supported Llama/Ollama and Gemini pairing in opposite roles. Unknown model families fail closed. Keep the test lock on during development. No credentials or additional generation are needed to inspect the original pilot.

For cross-family calibration, evaluate the same experiment once with deterministic checks and once with the other model family. Use the identical response set and supply both evaluation IDs. Never mix development labels with held-out validation or use held-out results to adjust the verifier.

```powershell
$api='http://127.0.0.1:8000/api'
$judge=Read-Host 'Cross-family LLM evaluation ID'
$rules=Read-Host 'Matched deterministic evaluation ID'
$pair="$api/evaluations/$judge/paired-metrics?deterministic_id=$rules"
Invoke-RestMethod $pair
# Only after freezing the protocol, unlocking held-out evaluation and completing independent review
Invoke-RestMethod "$pair&final=true"
```

The final route requires two completed evaluations of the same complete, non-pilot held-out experiment. It requires at least 50 distinct matched responses per language (150 total for this paired comparison). A binary human judgment and binary outputs from both verifiers are needed for a calibration pair. Repeated identical human votes count once. Conflicting or inconclusive votes are excluded. Compare each verifier's precision, recall and F1 on the same labeled responses. Other metrics still cover the full experiment. Inspect exclusion counts. The API checks coverage but cannot guarantee independent review. Collect labels blind to model identity and automated verdicts, and report the sample design.
