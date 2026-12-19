# Phase 4 research workspace

Use the [frozen v3 verifier and dev replay](verifier-v3.md) for current comparisons. Select `v3-baseline-pre04` and `v3-rem-pre04`. The historical Phase 4 QA record describes v2.

From the repository root use two PowerShell terminals. Install the prerequisites in README first. Only one API process should own the local experiment database. Shutdown waits for in-flight model calls. Never start another API or pilot process against an active run.

```powershell
$env:OMP_NUM_THREADS='2'
$env:OPENBLAS_NUM_THREADS='1'
$env:OLLAMA_MODEL='llama3:latest'
$env:TRUSTLENS_ALLOW_HELD_OUT='false'
.\start-backend.ps1
```

```powershell
npm.cmd --prefix frontend run dev -- --host 127.0.0.1
```

Open [TrustLens](http://127.0.0.1:5173). The [API](http://127.0.0.1:8000/docs) is intended for trusted local users. The Windows thread limits are set before FAISS, PyTorch and NumPy load. Keep them in place for smoke tests too.

## Reproduce a development comparison

1. In Run evaluation choose Ollama, dev, pre, all three languages and variants, limit 9. Start generation. When complete, use Evaluate with deterministic verification. For the captured baseline reuse `v3-baseline-pre04` instead. Resume skips previously successful responses.
2. In Remediation & validation inspect `rem-dev-v1`. Create a new ID only for a new condition. On dev the relevant page ranked as low as fifth, so v1 uses five scheme-scoped chunks. The configuration hash covers the ID, dev origin, template, language directives, system instruction hash, FAISS checksum and retrieval settings, excluding the timestamp. The experiment stores exact generated inputs separately from original questions. Only validated retrieved text and the user question go to the generator. Benchmark answers remain outside generation.
3. Choose the same provider, split and filters. Generate & evaluate queues inference, then runs Phase 3 on the original prompt and the new answer. Run activity polls the queue. If generation fails, resume it. If only evaluation fails, inspect the job and evaluate the completed experiment again. Retain failed rows for audit. A frozen ID cannot be overwritten.
4. Compare the matching evaluation IDs. The API rejects unpaired sets, differing target digests, verifier settings, source snapshots and mock flags. Check transitions even when metric denominators change. PASS and FAIL alone contribute to success. Inspect indeterminate and error rows separately. The dashboard reports exploratory automated rates. The JSON export includes calibration, metrics and raw cases. CSV contains one record per response with nested evidence serialized as JSON. Text that could start a spreadsheet formula receives a leading apostrophe in CSV.
5. Use Failure explorer to inspect spans, verified quotes and drift. In Evidence search try English, हिन्दी or বাংলা. For independent review send a reviewer directly to the local path `/?review=EVALUATION_ID` without showing them scored examples. Blind mode hides decisions in the interface. It is not an access-control boundary.

## Held-out protocol for Phase 5

Keep test locked until benchmark translation review, template selection, model versions and the scoring protocol are settled. Have humans review and approve the benchmark prompts using the [Phase 2 process](phase2.md). These approvals are separate from response annotations. Retain the frozen hashes. Do not inspect held-out failures to change the configuration.

After authorization, set `$env:TRUSTLENS_ALLOW_HELD_OUT='true'` in the backend terminal and restart the idle server. Configure independent Gemini access via the ignored environment file. For each target choose test, all schemes, all languages, all variants and limit 324. Confirm the blind-test warning. Run the baseline and the same frozen treatment with identical filters. The remediation POST also requires `"allow_test": true`. Compare deterministic to deterministic, then cross-family to cross-family. Evaluate each saved experiment with both deterministic and cross-family LLM verification. Never count self-judging as final verification.

Select 50 distinct held-out responses per language in advance, stratified across schemes and variants. Have independent fluent reviewers use the direct blind link and record their own ID, verdict, severity and notes based on the question, raw answer and official pages. Use the same response IDs for both verifiers. Submit once per reviewer. Conflicting or nonbinary labels do not count toward the unique 50-per-language quota. The validation confusion matrix includes every comparable reviewer vote. The final paired gate uses only concordant binary judgments comparable across both verifiers. Additional distinct responses may be needed. Progress belongs to one experiment. New generated answers need their own reviews.

Check `GET /api/evaluations/{llm_id}/paired-metrics?deterministic_id={rules_id}&final=true` for each reportable experiment. Keep exploratory and final results separate. Restore the held-out lock after the run.
