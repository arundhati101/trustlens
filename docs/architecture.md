# TrustLens architecture and viva notes

TrustLens evaluates how a target model answers historical scholarship questions in English, Hindi and Bengali. The [README diagram](../README.md#architecture) shows where evidence, model outputs and independent reviews enter the system. All runtime databases live in the ignored `artifacts/` directory. Use one API process on loopback.

## How a question moves through the system

### Phase 1. Source pages and search

The source registry in `backend/app/sources.py` identifies four Ministry of Tribal Affairs documents by URL, version and filename. JSON sidecars record download time and SHA-256. PyMuPDF extracts NFC text by physical page, starting at 1. Each overlapping chunk has an inclusive start and exclusive end in that page. The ingestion pipeline flags low-text pages. It skips identical documents and replaces stale chunks when a source changes.

`intfloat/multilingual-e5-small` uses the literal prefixes `query: ` and `passage: ` in every language. L2 normalization makes the inner product a cosine score. FAISS IndexFlatIP ranks 384-dimensional vectors and SQLite maps vector positions back to chunks. The lookup checks file hashes, filters by scheme, validates source text and preserves the supporting span. The audit found 243 chunks and a maximum passage length of 312 tokens with zero truncations.

### Phase 2. Benchmark and experiments

Each base question binds a scheme, document ID, page, exact quote and required facts. Canonical, paraphrased and false-premise prompts in three languages share one split per base question. Seed 27 allocates six dev and nine held-out questions per scheme. Translation review is separate from later annotation of answers.

The runner snapshots the selected prompts, model settings and provider digest where available. One worker schedules a bounded sequence of generation calls. Cancellation stops scheduling and resume skips successful rows. Ollama served the local Llama pilot. The Gemini adapter is implemented and was not used for these pilot answers. Production evaluation rejects mock responses.

### Phase 3. Verification

For bracketed references v3 validates the document and page against SQLite before extracting claims. It masks recognized labels such as `[doc_id p.3, III]` for analysis, retains raw text and records tag offsets. The Roman suffix does not prove the section exists. A tag pointing to a valid page can still accompany a false claim.

The LangGraph workflow extracts claims and detects script, retrieves three scheme-specific passages plus the grounded reference, validates citations, verifies claims, checks required facts and premise handling, then assigns severity and verdict. The deterministic verifier uses entity, number and polarity checks with E5 similarity. The LLM option uses a structured judgment. Provider failures surface as errors. The historical self-judging run is exploratory.

The metrics engine excludes indeterminate and error rows from binary success. It includes assessed indeterminate rows in coverage. A multilingual gap requires complete evaluable triplets for the same question and variant. Agreement treats FAIL as positive. A denominator of zero yields null.

### Phase 4. Controlled intervention and review

The remediated generator receives the original question and five validated passages from the same scheme. It must use the requested language, test assumptions and cite supplied pages. The scoring path still sees the original question. A paired comparison requires the same prompt set, target, split, verifier configuration and provenance. It reports fixes, regressions, unchanged verdicts and nonbinary outcomes.

React uses FastAPI through the Vite proxy. The explorer hides automated verdicts by default. Blind review is a presentation feature, not an authorization boundary. Independent annotations append to a separate table. JSON includes cases and metrics. CSV includes a UTF-8 BOM, spreadsheet formula escaping and nested JSON fields. The Phase 5 audit compares HTTP results to SQLite without writing to the experiment store.

## SQLite ownership

| Database | Table | Responsibility |
|---|---|---|
| fixtures.sqlite3 | fixture_checks | Isolated synthetic connectivity history |
| fixtures.real.sqlite3 | documents | Scheme, source version, URL, SHA-256 and page count |
| Same | pages | Extracted page body and text quality flag |
| Same | chunks | Document and page span, quote, heading and FAISS position |
| Same | manifest | Encoder key and index checksum |
| fixtures.experiments.sqlite3 | reviews | Prompt translation review history |
| Same | experiments | Provider, model, selection snapshot, run status and mock flag |
| Same | model_responses | Raw answer, latency, attempts, usage and error per run and prompt |
| Same | evaluation_runs | Verifier configuration, timestamps and linked experiment |
| Same | response_evaluations | Verdict, severity, script, coverage, premise and citation JSON |
| Same | claim_verdicts | Atomic label, original offsets and linked evidence per claim |
| Same | human_annotations | Independent append-only reviewer decisions |
| Same | remediation_configs | Immutable recipe snapshot by remediation ID |
| Same | remediation_jobs | Experiment, requested evaluation and recipe linkage |

A response ID combines the experiment ID and prompt ID. Re-evaluation adds rows under a new evaluation ID. Five evaluations of nine cases therefore describe only 18 distinct answers here.

## HTTP route map

All paths below start with `/api`. See the [local OpenAPI schema](http://127.0.0.1:8000/docs) for request fields.

| Method | Paths | Purpose |
|---|---|---|
| GET | `/health`, `/schemes`, `/ingestion` | Corpus readiness |
| POST | `/ingestion`, `/retrieve` | Index or search passages |
| GET | `/dataset/summary`, `/dataset/questions`, `/models/status` | Counts, filters and provider readiness |
| PATCH | `/dataset/prompts/{prompt_id}/review` | Human prompt review |
| GET, POST | `/experiments`, `/evaluations`, `/annotations` | List or create records |
| GET | `/experiments/{run_id}` | Progress and stored outputs |
| POST | `/experiments/{run_id}/cancel`, `/experiments/{run_id}/resume` | Generation control |
| GET | `/evaluations/{id}`, `/evaluations/{id}/cases`, `/evaluations/{id}/metrics` | Decisions, case details and rates |
| GET | `/evaluations/{id}/paired-metrics` | Compare deterministic and cross-family judges on one experiment |
| GET, POST | `/remediations` | Inspect or freeze recipes |
| POST | `/remediations/{id}/run` | Schedule grounded generation and verification |
| GET | `/remediations/jobs`, `/remediations/compare` | Job status and paired treatment results |
| GET | `/validation/summary`, `/exports/{id}?format=json`, `/exports/{id}?format=csv` | Independent review progress and report download |
| GET | `/models`, `/datasets`, `/fixtures` | Legacy fixture diagnostics |
| POST | `/fixtures` | Generate a synthetic connectivity check |

## Freeze and audit boundaries

The v3 manifest hashes normalized UTF-8 source for `evaluation.py`, `verifiers.py`, `embedding.py`, `knowledge.py` and `metrics.py`. The canonical manifest digest covers sorted JSON, including version, dev origin and retrieval depth. The audit compares that digest with the recorded v3 evaluations. The separate `rem-dev-v1` hash covers its recipe, instruction digest, template, language map and FAISS checksum. The audit checks its timestamp separately. See the [audit transcript](phase5-qa.md) for all hashes.

Hash checks detect drift relative to the recorded inputs. They cannot validate a translation or establish that a claim follows from its citation. The repository scan covers current source and staged versions. It does not certify Git history or private environment files.

## Five questions for judges and the viva

1. **Why keep the answer text after scoring?** We could replay the same nine grounded answers. V2 flagged five for language drift. V3 flagged one after separating citation IDs.
2. **Why check the judge?** Llama marked 19/19 of its own baseline claims supported. The v2 deterministic verifier supported 5/19. Independent humans must determine which judgments were correct.
3. **Why is success 50% with nine prompts?** Four passed, four failed and one was indeterminate. Four divided by eight gives 50%. All nine remain in the paired report.
4. **Does the 100-point gap prove Bengali users receive worse service?** No. Only two matched triplets qualified. Two Bengali replies also contain a spelling the current verifier missed.
5. **What would make the results reportable?** Approve translations, complete the planned runs with frozen settings, compare independent verifier families and collect comparable human labels. Today zero of 150 are available.
