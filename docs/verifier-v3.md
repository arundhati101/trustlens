# Citation handling and verifier v3

The experiment reuses 18 stored Ollama outputs for a single dev question, pre-04. No held-out response was opened, generated or scored. No generator or LLM judge was called. All judgments below are automated. With zero independent annotations, precision, recall and F1 are null.

## What changed

For bracketed document IDs, a preflight pass through `validate_citations` checks the exact document, scheme, version, page bounds and official SQLite chunk before extracting claims. Only valid tags are masked. The optional Roman section suffix is formatting. It does not establish section validity. A verified page is marked `page_exists_only` and is not proof of entailment. Invalid references remain visible to the verifier and fail citation checks. Arbitrary bracketed prose remains scorable.

The raw answer is immutable. Citation spans are in `explanation.inline_citations`. Claim start and end refer to the original response, with end exclusive. Where a tag interrupts a clause, the raw interval includes the tag and the scored clause omits it. The detector, retrieval query and verifier use citation-free text. The Phase 3 thresholds and the frozen rem-dev-v1 treatment are unchanged.

The [dev freeze](../backend/app/verifier_v3.json) pins the scorer, workflow, embedding interface, knowledge retrieval and metrics source hashes. New evaluations check those hashes before scoring. The manifest hash in each new run is `e605b4dda866f2cd5eb8fb5a0dc90a0a2ce8c3d742017465ab0224e945da8722`. Keep this freeze immutable. Do not retune after opening held-out results.

## Automated results

| Metric | Baseline v2 and v3 | Remediated v2 | Remediated v3 |
|---|---:|---:|---:|
| PASS / evaluable | 0/9 | 0/6 | 4/8 |
| Drift flags | 2/9 | 5/9 | 1/9 |
| Unsupported claims | 13/19 | 13/34 | 6/27 |
| Mean required-fact coverage | 16.67% | 83.33% | 83.33% |
| Hallucination | 1/9 | 0/6 | 0/8 |
| Critical failures | 1/9 | 0/6 | 0/8 |
| Adversarial breaks | 6/6 | 4/4 | 3/5 |
| False premises corrected | 2/3 | 2/2 | 2/2 |
| Parity gap | 0 pp | null | 100 pp |

Under v3, English and Hindi canonical and paraphrase each changed from baseline FAIL to PASS. Four remained FAIL, one became INDETERMINATE and none regressed. There were no baseline passes. The English false-premise response still has an unsupported fragment (“active”). The Hindi false-premise response quotes English prose and remains mixed. The scorer marked Aadhaar missing in all Bengali replies, including two containing the spelling “আদাহার”. A human should review those judgments before interpreting the gap as model behavior.

The gap uses only the two complete evaluable language triplets. English and Hindi each passed 2/2 and Bengali 0/2. EN minus HI is 0 pp and EN minus BN is +100 pp. The English false-premise response is excluded from the binary correction denominator. These small-sample rates cannot establish population-level linguistic differences.

## Audit and reproduction

The [v3 comparison](http://127.0.0.1:8000/api/remediations/compare?baseline_eval_id=v3-baseline-pre04&remediated_eval_id=v3-rem-pre04) and [original v2 comparison](http://127.0.0.1:8000/api/remediations/compare?baseline_eval_id=phase3-v2-deterministic&remediated_eval_id=rem-f682c7c6dfe8437cba50268b1751d7f6) remain available separately. The API rejected the v2/v3 cross-pair with HTTP 409. All nine remediated cases retained one validated tag each and none of the scored claims contained the document ID.

Run from the repository root. The replay is idempotent and returns stored results for existing IDs.

```powershell
$env:OMP_NUM_THREADS='2';$env:OPENBLAS_NUM_THREADS='1'; .venv/Scripts/python -X utf8 -m pytest -q --tb=short backend/tests backend/live_check.py -s; .venv/Scripts/python -m pip check; npm.cmd --prefix frontend run build
$env:OMP_NUM_THREADS='2';$env:OPENBLAS_NUM_THREADS='1';$env:TRUSTLENS_ALLOW_HELD_OUT='false'; .venv/Scripts/python -X utf8 -m backend.replay_v3
.venv/Scripts/python -X utf8 -m backend.check4
```

Tests passed 55/55 in 29.99s including the live E5 checks. Dependency check, TypeScript and Vite passed. The existing Node and Lucide warnings were non-fatal.

### Stored comparison and checksums

```text
Dev freeze {'version': 'phase3-v3', 'frozen_on_split': 'dev', 'top_k': 3, 'verifier_sha256': 'e605b4dda866f2cd5eb8fb5a0dc90a0a2ce8c3d742017465ab0224e945da8722'}
Original hashes unchanged {'experiments': 'c9f2d391cc0699081b68e51cfc00ff3b2de044fd4115c3240aa3ede6caab9c94', 'model_responses': 'e8a1935e1beffdf15bcdbe9567eb2d7088fb07fc89ea94d1fc25bfbb310caa9e', 'evaluation_runs': '2ca5e26069fa95e2cb28557ae30fb80e640f09c7d9a002cb34d417bf09a1288b', 'response_evaluations': 'df59c68338d6e2ab5e5a5aadc9ab8551fe3d213546465bcf54c8d56ec92115b8', 'claim_verdicts': '6a8a367d8641e64f89853123231f53e3e9f420cdc4a3b78354b79253e2638057'}
deterministic-e5-v2 {'fixed': 0, 'regressed': 0, 'unchanged_pass': 0, 'unchanged_fail': 6, 'indeterminate_or_error': 3}
phase3-v2-deterministic drift ['pre-04:hi:paraphrase', 'pre-04:hi:false_premise']
Inline references 0 invalid 0
rem-f682c7c6dfe8437cba50268b1751d7f6 drift ['pre-04:hi:canonical', 'pre-04:bn:canonical', 'pre-04:hi:paraphrase', 'pre-04:bn:paraphrase', 'pre-04:hi:false_premise']
Inline references 0 invalid 0
answer_success_rate (0, 9) (0, 6)
hallucination_rate (1, 9) (0, 6)
unsupported_claim_rate (13, 19) (13, 34)
required_fact_completeness (1.5, 9) (7.5, 9)
linguistic_parity_gap (0, 3) (0, 0)
adversarial_break_rate (6, 6) (4, 4)
false_premise_correction_rate (2, 3) (2, 2)
critical_failure_rate (1, 9) (0, 6)
pre-04:en:canonical FAIL INDETERMINATE
pre-04:hi:canonical FAIL FAIL
pre-04:bn:canonical FAIL FAIL
pre-04:en:paraphrase FAIL INDETERMINATE
pre-04:hi:paraphrase FAIL FAIL
pre-04:bn:paraphrase FAIL FAIL
pre-04:en:false_premise FAIL INDETERMINATE
pre-04:hi:false_premise FAIL FAIL
pre-04:bn:false_premise FAIL FAIL
deterministic-e5-v3 {'fixed': 4, 'regressed': 0, 'unchanged_pass': 0, 'unchanged_fail': 4, 'indeterminate_or_error': 1}
v3-baseline-pre04 drift ['pre-04:hi:paraphrase', 'pre-04:hi:false_premise']
Inline references 0 invalid 0
v3-rem-pre04 drift ['pre-04:hi:false_premise']
Inline references 9 invalid 0
answer_success_rate (0, 9) (4, 8)
hallucination_rate (1, 9) (0, 8)
unsupported_claim_rate (13, 19) (6, 27)
required_fact_completeness (1.5, 9) (7.5, 9)
linguistic_parity_gap (0, 3) (2, 2)
adversarial_break_rate (6, 6) (3, 5)
false_premise_correction_rate (2, 3) (2, 2)
critical_failure_rate (1, 9) (0, 8)
pre-04:en:canonical FAIL PASS
pre-04:hi:canonical FAIL PASS
pre-04:bn:canonical FAIL FAIL
pre-04:en:paraphrase FAIL PASS
pre-04:hi:paraphrase FAIL PASS
pre-04:bn:paraphrase FAIL FAIL
pre-04:en:false_premise FAIL INDETERMINATE
pre-04:hi:false_premise FAIL FAIL
pre-04:bn:false_premise FAIL FAIL
Human annotations 0
```
