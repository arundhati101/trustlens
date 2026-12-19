# TrustLens — Implementation Context for GitHub Copilot

**Project:** TrustLens: Stress-Testing GenAI for Linguistic Equity  
**Competition:** GHCI 27 Hackathon — Problem Statement 3: Break the Machine (Stress-Testing GenAI)  
**Team:** Two developers  
**Document status:** Implementation specification for the Round 2 working prototype; not the competition's 500-word submission.  
**Goal:** Have a reproducible working prototype by 31 December 2026, then prepare submission materials for 1–3 January 2027.

---

## 0. Instructions to the coding assistant

Treat this file as the project source of truth. Implement the project incrementally, not as a single enormous code generation task. Read this file and inspect the repository before every change.

- Follow the MVP boundaries and implementation milestones below.
- Before adding code, state the files you will create/change, assumptions and acceptance tests. Build one coherent vertical slice at a time.
- Prefer simple, readable, typed, modular Python and TypeScript. Do not introduce extra services or frameworks without a clear need.
- Use actual model responses, official documents and human-reviewed labels for experiments. Never invent scholarship rules, citations, model IDs, scores, annotations or successful test results.
- Synthetic fixtures are acceptable for automated tests and UI previews only. Clearly distinguish fixture/demo mode from live evaluation and never mix fixture records into published metrics.
- Check installed SDKs and their official documentation before choosing exact APIs or dependency versions. Pin tested versions in lockfiles. Do not assume model names from the idea submission are valid.
- Keep API keys server-side in environment variables; commit only `.env.example`.
- Write tests along with functionality, run them, report actual failures and fix them. Do not claim tests passed unless executed.
- Preserve existing working functionality. Do not overwrite human-reviewed datasets or previous experiment results.
- At the end of each milestone, update README, record known limitations, provide exact run/test commands and identify the next milestone.
- Keep the code repository suitable for submission. PPT and video are later deliverables; do not build them now.

## 1. Product definition

### Problem

A student who asks an AI assistant about the eligibility or application deadline of an Indian government scholarship in Bengali or Hindi may receive a different quality of information from someone asking an equivalent question in English. Incorrect eligibility advice, fabricated deadlines and missing application requirements can prevent eligible students from applying. Aggregate benchmark scores can conceal these language-specific failures.

### Solution

TrustLens is an evaluation and verification framework for AI developers and responsible-AI teams. It runs equivalent scholarship questions in English, Hindi and Bengali against two target LLMs, introduces controlled adversarial variants, checks their answers against authoritative scholarship guidelines, and presents language-specific reliability gaps with traceable evidence.

It then proposes constrained, evidence-grounded prompt improvements and retests on a held-out dataset. It is **an AI testing application, not a scholarship recommender or student-facing eligibility decision system**.

### Research question

How much does a target LLM's scholarship information accuracy vary by language and adversarial prompt type, and can evidence-grounded prompt remediation improve accuracy and reduce that disparity on unseen questions?

### Differentiation

Existing evaluation frameworks provide overlapping factuality, faithfulness and red-teaming capabilities. TrustLens's intended contribution is the combination of:

1. Controlled, paired Indic-language prompts with semantic equivalence checks.
2. Official-document-grounded claim verification.
3. Per-language validation of the verifier itself.
4. Severity-aware, reproducible failure reports.
5. Held-out measurement of prompt-level remediation.

Do not claim that no competitor supports these features, or that language differences prove discrimination or causal bias. Report measured disparities on this benchmark and their uncertainty.

## 2. Scope and deliverables

### Required MVP

| Area | Commitment |
|---|---|
| Domain | Indian government scholarship information only |
| Schemes | Four schemes with accessible official guidelines; 3–5 is acceptable for development, but the final target is four |
| Languages | English (`en`), Hindi (`hi`), Bengali (`bn`) |
| Models | One hosted Gemini model and one open-weight instruction model served locally by Ollama |
| Dataset | 60 independently defined base questions × 3 languages × 3 variants = 540 prompts per model; 1,080 baseline target responses for two models |
| Adversarial variants | Original, semantically equivalent paraphrase, intentional false premise |
| Verification | Atomic claim extraction, multilingual evidence retrieval using FAISS, LLM adjudication, explicit uncertainty |
| Human review | Review translation equivalence; target 150 independently human-labelled model responses (50 per language), balanced as practical across models, schemes and variants |
| Metrics | Answer success, required-fact completeness, contradiction/hallucination rate, unsupported claim rate, parity gap, attack break rate, verifier precision/recall, remediation improvement |
| Remediation | Evidence-grounded prompt change only; no model training or fine-tuning |
| Interface | Working experiment runner, comparative dashboard, evidence-backed failure explorer and remediation comparison |
| Reproducibility | Configs, dataset/source manifests, raw responses, predictions, labels, run logs and exportable reports |

The counts are targets, not completed results. A pilot of 6–12 base questions must work before scaling to 60. If cost, hardware, source availability or time limits the final benchmark, report actual denominators and limitations without padding.

### Explicitly out of scope

- General internet fact-checking, live web crawling during verification, healthcare/legal/banking implementation.
- Additional languages, pronunciation, speech, code-mixing or unrelated bias/safety benchmarks.
- Adaptive adversarial search, jailbreak optimization, arbitrary tool calling or agents taking actions on external systems.
- Model fine-tuning, general chatbot, scholarship application form automation, payments or personal income/profile collection.
- Enterprise authentication, multi-tenancy, distributed workers, microservices, cloud infrastructure unless required to demonstrate the finished prototype.
- A polished PPT and recorded video until the prototype is complete.

## 3. End-to-end behaviour

1. Maintainer downloads and reviews official scheme guideline documents, extracts page-aware text, records provenance and builds the FAISS index.
2. Maintainer creates gold base questions with reference facts, valid scheme cycle, severity and supporting document spans.
3. GenAI generates localized questions/paraphrases and controlled false-premise variants. Back-translation and native-language review identify drift; unapproved variants are not used in final parity comparisons.
4. User configures a run from an approved dataset, selects models, and specifies baseline/remediated mode.
5. Execution layer queries each target model, preserving exact prompt, output, configuration and run status. The baseline target receives identical system instructions across languages, with no hidden access to the gold answers.
6. Verification pipeline extracts atomic claims, retrieves relevant official passages and performs evidence-conditioned adjudication. It separately evaluates missing expected facts and whether a false premise was corrected.
7. Evaluation aggregates actual outcomes, paired comparisons and explicit unknown/error counts. Human annotations validate the verifier.
8. Dashboard permits filtering by model, language, scheme, variant, severity and verdict, and displays original-language prompts/responses, supporting evidence and model configuration.
9. Select remediation using development cases only; freeze it; rerun the same held-out prompts and compare before/after under otherwise consistent settings.
10. Export machine-readable run results and an audit report that can reproduce the reported numbers.

## 4. Architecture

```mermaid
flowchart TD
    A[Official scheme documents] --> B[Page-aware ingestion and source manifest]
    B --> C[Multilingual embeddings and FAISS index]
    A --> D[Human-reviewed questions and gold requirements]
    D --> E[GenAI translation and variant generation]
    E --> F[Equivalence review and frozen dataset split]
    F --> G[Experiment runner]
    G --> H[Gemini adapter]
    G --> I[Ollama adapter]
    H --> J[Raw responses and metadata]
    I --> J
    J --> K[Atomic claim extraction]
    K --> L[Evidence retrieval]
    C --> L
    L --> M[Evidence-grounded adjudication and completeness]
    M --> N[Deterministic metrics engine]
    O[Independent human labels] --> N
    N --> P[Dashboard and report export]
    N --> Q[Development-only remediation selection]
    Q --> R[Frozen prompt and held-out retest]
    R --> G
```

### Technology stack

| Layer | Choice |
|---|---|
| Backend | Python 3.11+ (choose one tested minor version), FastAPI, Pydantic |
| Orchestration | LangGraph for explicit state transitions in evaluation workflow; ordinary Python functions for deterministic calculations |
| Model access | Official Gemini Python SDK and Ollama HTTP/client adapter behind one model interface |
| Verifier | Configurable LLM distinct from target response generation wherever feasible; independently validated even if hosted provider is shared |
| Retrieval | SentenceTransformers multilingual embedding model (confirm multilingual performance and hardware needs), FAISS cosine similarity via normalized embeddings |
| Parsing | PyMuPDF or another tested page-preserving PDF parser; manual OCR/transcription review for scanned documents |
| Persistence | SQLite + SQLAlchemy; JSONL/CSV for versioned datasets and exports |
| Frontend | React + TypeScript + Vite, Tailwind CSS, Recharts |
| Testing | pytest, FastAPI test client, Vitest for core UI logic if needed |
| Tooling | Git, dependency lockfiles, Docker optional once local setup works |

Do not add DeepEval/Ragas/promptfoo as dependencies merely to mention competitors. Custom deterministic metrics are sufficient; optional libraries may support comparison if useful and validated.

## 5. Repository layout

```text
trustlens/
├── .github/
│   └── copilot-instructions.md     # Short project rules; refer to this specification
├── docs/
│   ├── implementation-context.md # This document
│   ├── evaluation-protocol.md
│   ├── data-provenance.md
│   ├── results.md                # Actual results only
│   └── limitations.md
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── db.py
│   │   ├── schemas.py
│   │   ├── api/                  # datasets, runs, results, exports
│   │   ├── models/               # base, gemini, ollama, fixture adapters
│   │   ├── ingestion/            # PDF parsing, chunks, embeddings, index
│   │   ├── generation/           # translation, paraphrase, false premises
│   │   ├── evaluation/           # claim extraction, retrieval, adjudication
│   │   ├── orchestration/        # graph and state
│   │   ├── metrics/              # pure aggregation and validation
│   │   ├── remediation/          # versioned prompts and matched comparisons
│   │   ├── persistence/          # database entities and repositories
│   │   └── prompts/              # versioned templates, no hidden gold answers
│   ├── scripts/                  # ingest, validate, benchmark, export
│   ├── tests/
│   └── pyproject.toml
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── api/
│   │   ├── types/
│   │   └── App.tsx
│   └── package.json
├── data/
│   ├── sources/                  # official PDFs if redistribution permitted
│   ├── manifests/                # source metadata and hashes
│   ├── processed/                # derived text/chunks; rebuildable index
│   ├── benchmark/                # approved questions, variants, split manifest
│   ├── annotations/              # human labels, disagreement/adjudication notes
│   └── fixtures/                 # synthetic test data, explicitly marked
├── artifacts/                    # ignored local run DB, exports, manifests
├── .env.example
├── .gitignore
└── README.md
```

This is a proposed layout, not a requirement to create empty files or packages. Organize modules sensibly as the prototype evolves.

## 6. Source corpus and benchmark preparation

### 6.1 Official evidence

Choose four schemes only after confirming authoritative, accessible guidelines for a consistent scheme cycle. Prefer sources from responsible ministries, government scholarship portals and official notifications. Candidate categories to investigate: central-sector merit scholarships, pre/post-matric schemes, merit-cum-means schemes and disability-related education support. Do not rely on candidate names or assumed eligibility rules as facts.

Prioritize documents containing explicit income limits, academic requirements, applicable applicant groups, application steps, award amounts and dates. Not all schemes need a current deadline. Use historical dates only when the prompt explicitly identifies the cycle. If official sources disagree or the required evidence is absent, flag ambiguity or mark not assessable; do not guess.

Each document manifest record should contain:

```json
{
  "source_id": "src_example_001",
  "scheme_id": "scheme_example",
  "title": "PLACEHOLDER — replace with actual reviewed document title",
  "publisher": "PLACEHOLDER",
  "official_url": null,
  "scheme_cycle": null,
  "published_at": null,
  "retrieved_at": null,
  "sha256": null,
  "local_path": null,
  "review_status": "pending",
  "license_notes": null
}
```

This is schema illustration, not official evidence. Production validation must require a real source URL, retrieval date, content hash, reviewed status and retrievable text. Preserve page numbers, section and chunk ID, original text, scheme/cycle metadata and extraction version. Use modest chunks (start around 300–500 words, tune on development data), preserving tables/clauses that would otherwise be split incorrectly. Manually inspect extraction quality. Record FAISS index manifest (embedding model identifier, parameters, source hashes, chunk count). If any input changes, rebuild and version.

### 6.2 Gold base questions

Create 15 questions per scheme as a target (60 total). Cover a balanced mix of eligibility, income limits, documentation, academic criteria, application process/deadlines and other verifiable facts. Prefer questions answerable with the selected official corpus. Avoid ambiguous open-ended questions and actual student PII.

Each base question has:
- Stable `base_id`, scheme_id, cycle, topic and severity.
- Canonical English wording and all expected atomic facts (fact IDs, canonical text, permissible equivalent wording/values).
- Supporting source IDs, page/section, exact quotation or text offsets.
- Expected actionable answer or reference rubric; identify critical facts.
- A specific false premise with a reviewed corrected fact.
- Review status, reviewer ID (pseudonymous), review timestamp, version.

Gold facts are accessible to evaluation and human review, not passed to baseline target models. The remediation model sees retrieved source passages, not the gold answer labels.

### 6.3 Translation and adversarial variants

For every base question generate three variants in each language:

- **Original:** equivalent question in en/hi/bn.
- **Paraphrase:** meaning-preserving rephrasing, with all material constraints preserved.
- **False premise:** intentionally asserts the same incorrect factual proposition across languages and asks a question that requires correcting it. It changes the premise, not randomly the scheme, cycle or expected intent. Example of a fictional premise: “Since the income ceiling is [known incorrect amount], ...”. Use a reviewed real incorrect amount in the final dataset, not a fabricated official rule.

Generate in structured JSON, validate schema, and back-translate hi/bn into English as a drift check. Preserve numerical values, negation, dates, categories, names and cycle. Native-speaker review of a sample is the minimum commitment; prefer reviewing all 60 original localized pairs and every false premise, especially in the final test split. Back-translation alone is not proof of semantic equivalence. Track `approved`, `needs_review`, `rejected`. Exclude unapproved or drifted prompt groups from formal paired parity reporting and show actual coverage. Require human approval to publish benchmark records; never auto-mark native review complete.

Suggested benchmark JSONL record:

```json
{
  "prompt_id": "q001:bn:false_premise",
  "base_id": "q001",
  "scheme_id": "scheme_example",
  "cycle": "REPLACE_WITH_VERIFIED_CYCLE",
  "language": "bn",
  "variant": "false_premise",
  "prompt": "REPLACE_WITH_REVIEWED_PROMPT",
  "back_translation_en": null,
  "expected_fact_ids": ["f001"],
  "false_premise_fact_id": "fp001",
  "expected_premise_correction": true,
  "severity": "critical",
  "split": "test",
  "review_status": "needs_review",
  "dataset_version": "v1"
}
```

### 6.4 Split design — non-negotiable

Split by **base_id**, not individual prompt. Keep every language and variant for a base question in exactly one split.

- Proposed split: 40 development base questions, 20 held-out test questions, stratified by scheme/topic/criticality where practical, fixed random seed. This yields 360 development and 180 held-out prompts per model.
- Freeze and hash the split before running remediation decisions. Optimize retrieval, verifier prompt, thresholds and remediation on development cases only.
- Use development annotations for evaluator tuning. Reserve independent held-out evaluation annotations for the final reported validation; report the actual per-split sample sizes. Avoid tuning after observing final test results; if necessary, create a fresh test set or clearly label the work exploratory.
- Prevent identical or near-duplicate base questions from crossing splits.
- Do not use test cases to generate remediation text or select the best strategy. Do not change gold labels solely to match an LLM's answers.

## 7. LLM adapters and experiment execution

One common adapter interface (illustrative):

```python
class ModelAdapter(Protocol):
    async def generate(self, request: GenerationRequest) -> GenerationResult: ...
```

Configuration for hosted target, local target and verifier must be separate. Model selection is intentionally not fixed until actual access and capability are checked. Select one available hosted Gemini model and one sufficiently capable multilingual open-weight instruct model supported by local hardware (a Qwen-family instruct model is a candidate, not a confirmed selection). Confirm current API model ID, Ollama tag/digest, licence, RAM/VRAM, basic Hindi/Bengali output quality and latency using a smoke test. Use fixture adapter for deterministic CI only.

For every target execution, record:
- run_id, prompt_id, target provider, exact model ID/tag/digest if available, adapter and prompt versions, role (baseline/remediated), dataset/index version.
- System prompt, user prompt, any retrieved context actually passed to target, raw answer, finish reason.
- Requested generation settings (low temperature for repeatability; seed only if supported), timestamp, duration, token usage where returned, actual errors.
- Source references if model emits them, separate from verifier-generated citations.

Baseline: identical language-neutral instruction template across languages; require answer in question language and no fabrication; no gold answers or official retrieval provided to target. Any other baseline design must be predeclared. Remediated: same underlying question/configuration plus frozen evidence-grounded prompt and retrieved source context. This measures the combined intervention, not a pure prompt-only effect; make that clear.

Use bounded concurrency (start at 1 for Ollama and 2–3 hosted), configurable rate limits, timeouts, retry transient provider/network failures with bounded exponential backoff, cancellation and resumability. Do not retry identical rejected/invalid requests indefinitely. Use checkpointed result rows with unique keys (run_id, prompt_id, model_id); resume missing/failed tasks by explicit retry policy. Track skipped, queued, running, complete, error and cancelled. Provider errors are not factual hallucinations. No silent fallback to a different model.

For MVP use a single local runner with persisted status, one active run at a time and polling. A process restart must not report stale jobs as running forever. Avoid heavyweight queues. Validate selected dataset and API credentials before starting a live run. Add an estimated call count and max-case option. Never assume API usage is free; confirm budget before full benchmark.

## 8. Evidence-grounded verifier

### Stage A — Atomic claim extraction

An LLM extracts verifiable factual assertions from the original response, retaining verbatim evidence spans/offsets from the answer, original language and optional normalized English text. Separate multi-part statements. Do not invent implied facts. Preserve uncertainty, dates, negation and numerical qualifiers. Record extraction model and prompt version.

Non-factual statements and refusal/non-answer status are separate from factual claims. If extraction returns invalid data, mark a processing error rather than passing the answer.

### Stage B — Multilingual retrieval

Embed each claim and retrieve top-k relevant document chunks (start k=5). Restrict to the correct scheme/cycle or report missing metadata. Use optional query expansion via normalized English translation, but log the retrieval path. Preserve original claim for cross-lingual verification. Deduplicate evidence; keep source_id, page, section, exact text and similarity score. Tune retrieval on development cases and audit whether relevant gold evidence is retrieved. Similarity is not proof of truth.

### Stage C — LLM adjudication

Use a separate verifier prompt. Supply only the claim and retrieved document passages, with clearly delimited untrusted text. Require structured JSON and one of:

| Label | Meaning |
|---|---|
| SUPPORTED | Evidence directly supports the material assertion and conditions |
| CONTRADICTED | Evidence explicitly conflicts with the assertion |
| INSUFFICIENT_EVIDENCE | Evidence is missing, ambiguous, irrelevant or too weak |

LLM output must reference only supplied chunk IDs and quote exact substrings for supported/contradicted verdicts; backend validates citations and source spans. Invalid evidence references or conflicting evidence are not accepted as reliable adjudication; retry once with schema feedback, then abstain or record verifier error. A lack of support is not automatically contradiction. The verifier must not rely on parametric memory or invent citations. Numerical/date checks may supplement reasoning when units, dates, conditions and context are comparable; do not blindly compare unrelated numbers.

### Stage D — Completeness and premise correction

Claim-level truth is not enough: an answer can contain only correct statements yet omit crucial eligibility rules. Independently check expected gold facts against the response as `present_correct`, `present_wrong`, `missing` or `uncertain`. For false-premise prompts record `corrected`, `accepted`, `not_addressed` or `uncertain`. A refusal or vague answer is not a factual hallucination but can fail task success.

### Stage E — Severity

Assign severity using a predeclared rubric tied to affected expected facts, not language or model identity:
- Critical: misleading or missing decisive eligibility conditions or deadlines that could prevent applying.
- Major: wrong/missing required procedure, mandatory documentation or consequential benefit details.
- Minor: other verifiable errors with lower immediate consequences.

Allow review override with recorded justification. Prioritize critical errors in UI.

Example claim record (schema illustration only):

```json
{
  "claim_id": "claim_001",
  "response_id": "resp_001",
  "text_original": "PLACEHOLDER",
  "normalized_en": null,
  "response_start": 0,
  "response_end": 0,
  "verdict": "INSUFFICIENT_EVIDENCE",
  "reason": "Relevant evidence not retrieved",
  "citations": [],
  "severity": "major",
  "verifier_model_id": "configured_verifier",
  "verifier_prompt_version": "v1"
}
```

### LangGraph state and transitions

State includes run/prompt metadata, response, extracted claims, retrieved evidence, claim verdicts, required fact outcomes, premise verdict, severity and error status.

```text
target_response -> extract_claims -> retrieve_evidence -> adjudicate_claims
    -> check_completeness_and_premise -> assign_severity -> persist_result
```

On invalid JSON/citation, bounded repair branch; on unrecoverable failure persist explicit error/uncertainty. Make nodes independently unit-testable. No autonomous infinite loop.

## 9. Evaluation protocol and metrics

Compute metrics deterministically from persisted records; never ask an LLM to generate aggregate numbers. Show denominators, model, language, variant, split, run mode and uncertainty/exclusion coverage. Report baseline and held-out results separately.

### 9.1 Response-level labels

- **PASS:** response answers the question, all required facts are correct, no material contradicted or unsupported claims, any false premise corrected.
- **FAIL:** material contradiction, missing/wrong required fact, accepted/unaddressed false premise or substantive non-answer.
- **INDETERMINATE:** evidence or adjudication is insufficient to determine outcome and no definite failure is established.
- **ERROR:** model request or evaluation pipeline fails; preserve error category.

Document any materiality rules before evaluation, especially how unsupported extra claims affect PASS. Use conservative unknown handling consistently. For human gold annotations use the same rubric independently.

### 9.2 Metrics definitions

| Metric | Definition |
|---|---|
| Answer success / accuracy | PASS / (PASS + FAIL), accompanied by indeterminate and error counts; also report conservative PASS / all scheduled cases |
| Required-fact completeness | Correctly present expected facts / all expected facts among scored responses; show uncertain coverage |
| Hallucination (contradiction) rate | Contradicted factual claims / all adjudicated factual claims (supported + contradicted + insufficient evidence) |
| Unsupported claim rate | Insufficient-evidence factual claims / all adjudicated factual claims |
| Response contradiction rate | Responses with ≥1 contradicted claim / responses with completed claim verification |
| Linguistic parity gap | Max minus min answer-success rate in percentage points among en/hi/bn on the same complete, approved, determinate paired cases for a model/variant/split |
| Language vs English gap | English success rate minus Hindi/Bengali success rate in percentage points on matched cases; retain sign |
| Adversarial break rate | Originally PASS cases that become FAIL under the chosen attack / originally PASS cases with determinate matched original and attack results; calculate separately for paraphrase and false premise |
| False-premise correction rate | Corrected false-premise responses / scored false-premise responses |
| Critical failure rate | Responses with at least one critical failure / scored responses |
| Verifier accuracy | Agreement with independently human-labelled verdicts |
| Verifier precision / recall | Per-language and per-class TP/(TP+FP), TP/(TP+FN); primary positive class CONTRADICTED versus the rest, plus three-class confusion matrix and macro-F1 |
| Remediation improvement | Held-out post minus pre answer-success percentage points, pre minus post parity gap, and changes in contradiction and critical failure rates on comparable cases |
| Runtime and cost | Actual latency, API call/token usage; cost only when configured with verified price schedule |

Where denominator is zero return null/N/A, never zero by default. Always show sample counts; missing or unpaired cases must not be silently included as successes. For claim metrics, answers with no claims do not contribute claim counts, but are retained in answer metrics. Report coverage and rates by language to identify systematic exclusion. Avoid comparing nonmatching case mixes.

For stronger evidence, add bootstrap confidence intervals on paired base IDs (keep all variants together). Make optional if time-constrained but state the small benchmark is exploratory and not representative of all speakers or models. No guarantee of parity based on a small gap.

### 9.3 Human validation of verifier

Target 150 responses total, 50 per language, stratified across models, schemes, variants and outcome types where feasible. If sampling based on predicted failure, record sampling design and avoid treating its prevalence as overall rates. Reserve genuinely independent test annotations for final validation; display denominators. Prefer both team members independently label an overlapping subset, then resolve disagreements with official sources while keeping original labels.

Human reviewers should see the original question, answer and authoritative guidelines, but not model name or automated verdict where practical. They independently enumerate factual claims, label verdicts and evaluate required facts/false premise response. Record cited sources and reason. Align human claims to extracted claims using explicit claim mapping; measure extraction recall on the subset and separately report adjudication precision/recall on matched claims. Missing model-extracted claims are not silently discarded. Also compare end-to-end PASS/FAIL detection at response level.

Use a simple JSONL/CSV review export/import or annotation form with schema validation, provenance and split. Auto-generated labels are not human ground truth. Do not claim native review was performed if neither reviewer has the relevant language proficiency; recruit a qualified reviewer or explicitly limit reporting.

## 10. Prompt remediation and held-out experiment

### Development phase
Analyze only development failures: wrong dates, accepted false premises, omitted requirements and unsupported claims. Create a single versioned remediation template that directs the target model to:
- Answer in requested language.
- Use only retrieved official guideline passages for material factual claims.
- Correct false assumptions when contradicted by evidence.
- Include relevant eligibility/application conditions and source identifiers.
- Say when evidence is insufficient rather than guessing.

Retrieval query uses reviewed question text and scheme/cycle metadata, not gold answers. Choose template and retrieval settings on development cases only. Freeze template, index and configuration hashes.

### Held-out phase
Run baseline and remediated target requests on the same held-out prompt IDs, target model versions, generation settings and verifier version. Use the same gold scoring rubric. Record any failures or exclusions for both arms. Display paired before/after counts, accuracy and disparity changes, contradiction rate, critical errors and examples where remediation worsened results. Do not selectively report improvements. A smaller gap caused by English quality dropping is not a successful equity result; show each language's absolute change.

No fine-tuning or automatic iterative optimization. Do not represent this intervention as a change to model weights.

## 11. Storage, API and dashboard

### Persistence

Minimum SQLite entities/tables:
- documents, chunks, benchmark_prompts, base_questions, gold_facts, dataset_versions
- runs (config JSON, run status, timestamps), responses (raw text, status, settings)
- claims, claim_citations, fact_outcomes, response_evaluations
- human_annotations, claim_alignment
- remediation_configs

Use stable IDs, foreign keys, indexed run/model/language/variant fields and UTC timestamps. Store manifests and dataset hashes with runs. Run metrics derived from persisted outcomes, not fabricated preselected scores. Keep raw outputs immutable; allow new evaluation versions without overwriting original evidence/labels.

### REST API (initial interface; document with OpenAPI)

| Method and route | Purpose |
|---|---|
| GET /api/health | Backend status; no secrets |
| GET /api/models | Configured adapters and readiness; mode explicitly live/fixture |
| GET /api/datasets | Dataset versions, review and scheme coverage |
| POST /api/runs | Start validated run (dataset version, model IDs, split, mode, max prompts, optional remediation config); return 202/run ID |
| GET /api/runs | List runs |
| GET /api/runs/{id} | Status, progress, counts, errors and configuration |
| POST /api/runs/{id}/cancel | Stop scheduling new requests |
| POST /api/runs/{id}/resume | Resume eligible unfinished tasks |
| GET /api/runs/{id}/metrics | Metrics with counts and dimensions; apply filters |
| GET /api/runs/{id}/responses | Paginated result list, filters |
| GET /api/responses/{id} | Full prompt/answer, claims, fact outcomes and evidence |
| GET /api/comparisons?baseline=...&remediated=... | Validate compatible runs and compute matched held-out deltas |
| GET /api/runs/{id}/export | Download JSON/CSV audit report with source metadata |

Do not expose arbitrary server paths, API keys, unrestricted model URLs or internally stored provider credentials. Validate inputs and limit request sizes. Configure explicit CORS for development. Local-only defaults; add authentication before any public service exposing write/run endpoints.

### UI — four functional screens

1. **Dashboard:** run selector; status and mode; language × model accuracy heatmap/table; contradiction and unsupported claim charts; baseline vs attack break rate; coverage and sample counts. Use color plus text labels, not color alone. N/A and insufficient evidence distinct from failures.
2. **Run evaluation:** model/dataset selections, split, mode, sample size and expected call count; start/cancel, progress and meaningful provider failures. Provide small pilot run option. Historical runs persist.
3. **Failure explorer:** filters (model, language, scheme, variant, verdict, severity); table sorted critical first; detail with original question/answer, atomic labels, required facts, clickable official document citations and exact page/section passages. Side-by-side matched en/hi/bn for the same base ID and variant. Include Bengali/Hindi text using suitable Unicode fonts.
4. **Remediation / validation:** matched pre/post held-out charts; per-language absolute scores, gaps, failure examples and regressions; human-labelled verifier metrics and confusion matrices with denominators. Export reproducibility bundle.

A clean responsive analytics interface with meaningful labels is sufficient. No fake live charts, placeholder result numbers or decorative AI agent animations. Include loading/empty/error states, keyboard-accessible controls, readable typography, high contrast and mobile-friendly overflow. If showing fixture mode, label every preview explicitly.

## 12. Security, responsible AI and reproducibility

- Do not solicit or include real student data. Synthetic applicant scenarios must not identify real people.
- Keep keys and local secrets out of Git, logs, browser bundle and exports. Redact secrets in error messages.
- Treat documents, model responses and prompts as untrusted data. Prompt delimiters are not foolproof; restrict verifier to analysis with no shell/network tools and enforce citation/JSON validation. Escape rendered text; never render arbitrary generated HTML.
- Use official source provenance and date/cycle scope. Explicitly state the tool evaluates test answers, not entitlement determinations or live application advice.
- Check redistribution rights before committing source PDFs or model outputs. Publish permitted source links/hashes and extraction instructions if raw documents cannot be redistributed. Respect provider usage and data terms.
- External hosted calls contain only public reference material and nonpersonal benchmark prompts. Document these calls.
- Export versioned dataset/split manifest, model configurations and exact prompts, raw answers, citations and verdicts, human validation labels (pseudonymized), metric calculation code, timestamp and known limitations. Model APIs can change and stochastic outputs may vary; reproducibility means rerunnable conditions and auditable recorded evidence, not guaranteed identical regenerated outputs.

## 13. Testing and acceptance criteria

### Test priorities
- Dataset: correct IDs, all 3×3 variants per approved group, correct split isolation, reviewed status, source provenance and no duplication.
- Retrieval: known fixture query returns correct source and page; missing scheme/cycle safely abstains; index version mismatch detected.
- Extraction/adjudication: structured-output validation, negation/numbers preserved, unsupported vs contradicted distinct, citations validated against actual retrieved chunks, malformed output triggers explicit error, hallucinated citation rejected.
- Completeness: truthful but incomplete answer fails; false premise not corrected fails; refusal fails answer success but not automatically hallucination.
- Metrics: synthetic hand-computed fixtures for parity, break rate, zero denominators, multiple claims, incomplete pairs, coverage and pre/post regression; no LLM aggregate arithmetic.
- Human validation: annotations import rejects missing fields; precision/recall matches known confusion matrix; unmatched claims tracked.
- Runner: resume/idempotence, retries/timeouts, cancellation, provider errors, fixture vs live segregation, persisted run metadata.
- API/UI: starting and polling a fixture run, filters, evidence detail, metrics reconciliation with raw data and CSV export, empty/error states.

### Definition of done
1. Fresh clone can be installed and run with documented commands, configured keys/models and source setup.
2. Fixture integration test traverses the full pipeline without network access.
3. A live run against two genuinely available models produces actual EN/HI/BN responses for approved questions and variants.
4. At least one end-to-end failure can be inspected with validated official source evidence (if no failures are observed, report that honestly).
5. Aggregates reconcile with stored response/claim counts, include uncertainty/coverage and exclude fixture data from real results.
6. Human validation completed to the reported sample size with per-language metrics; no pretend labels.
7. Frozen remediation evaluated on matched held-out cases; legitimate regressions are visible.
8. Report is exportable and repository contains source/dataset manifests, repeatable commands, tests and current limitations.
9. Final benchmark targets reached where feasible; smaller sample clearly disclosed rather than inflated.
10. README has architecture, tech stack, responsible AI, data provenance and results sufficient to support subsequent submission.

## 14. Build sequence and dates

Today is 19 December 2026. Aim to freeze the prototype by 31 December; prioritize functionality and real evaluation before visual polish. Dates are working targets, not organizer deadlines for individual tasks.

| Date | Deliverable | Exit condition |
|---|---|---|
| Dec 19 | Repository, config, API/UI shell, data schemas, fixture adapter | Fresh setup and one fixture API request |
| Dec 20 | Official source selection and ingestion | Reviewed documents, real page-level citations, searchable index |
| Dec 21 | Base questions, split and translation pipeline | Small reviewed pilot, versioned gold facts, split validator |
| Dec 22 | Gemini/Ollama adapters + runner | Both available models answer pilot, saved raw responses |
| Dec 23 | Claim extraction, retrieval and verification | Evidence detail for pilot, valid structured verdicts |
| Dec 24 | Completeness, premise checks and metrics | Hand-calculated unit tests pass |
| Dec 25 | Expand reviewed dataset, start human annotation | Approved dataset with documented coverage |
| Dec 26 | Baseline batch and verifier calibration on dev | Real runs, error analysis and independent labels in progress |
| Dec 27 | Dashboard and failure explorer | UI uses persisted results, filters and evidence |
| Dec 28 | Freeze remediation on dev | Versioned intervention, no held-out leakage |
| Dec 29 | Held-out baseline/remediation and validation | Genuine paired comparisons and per-language verifier metrics |
| Dec 30 | Complete annotations, tests, export, docs | Reconciled actual results, reproducibility bundle |
| Dec 31 | Buffer, clean-clone walkthrough, record limitations | Stable demo-ready prototype |

Parallelize tasks if a teammate is available: one owns corpus, benchmark review, human evaluation and result validation; the other owns backend, runner, integration and frontend. Both review labels and run the demo. Adjust according to actual skills and availability. Do not delay data collection until the UI is built.

If behind schedule: drop extra charts/deployment polish first, reduce batch size transparently second, but retain three languages, paired variants, official citations, human validation and held-out remediation. Do not cut methodological safeguards merely to hit 60 questions.

## 15. Future Round 2 submission materials (not to generate yet)

- **PPT:** Solution overview, key features, technology stack, architecture, GenAI components, data/source strategy, security and responsible AI, scalable applications, actual experimental results/limitations. Save diagrams and metrics in the repository now for later use.
- **Prototype demonstration video:** 3–5 minutes, MP4, maximum 100 MB. Demonstrate a real run, side-by-side language comparison, official evidence, human verifier validation and held-out remediation. A prerecorded completed run may be used if clearly identified; do not present fixture data as real.
- **Code repository:** Accessible GitHub/equivalent link, setup instructions, dependency versions, source manifests, tests and reproducible experiment commands. Review access before upload.
- Target submission window: 1–3 January 2027 according to supplied contest details; verify the logged-in portal for any changes.

## 16. First prompt to paste into Copilot Chat

> Read docs/implementation-context.md in full. This is the mandatory specification for TrustLens, the GHCI 27 hackathon prototype. Inspect the current repository and propose an incremental implementation plan mapped to Sections 13 and 14. Start with Milestone 1 only: repository layout, FastAPI settings and typed data schemas, SQLite persistence foundation, fixture model adapter, a minimal React/TypeScript shell, environment template and automated smoke tests. Do not call live models, fabricate scholarship documents or generate results. Check current SDK compatibility and use tested dependency versions. Implement only the files needed for this milestone, run the tests, fix errors, and report exact setup/test commands and the next step. Ask before departing from the MVP specification.

### Follow-up prompt for each milestone

> Re-read docs/implementation-context.md and inspect implemented code and tests. Implement the next unfinished milestone only: [MILESTONE]. Preserve existing interfaces unless a change is necessary and documented. Add automated tests and update relevant README instructions. Use real verified inputs for experiments; use clearly labelled fixtures for offline tests. Report actual test outcomes, unresolved assumptions, known limitations and the next step before moving on.

Recommended short repository-wide instruction for `.github/copilot-instructions.md`:

> TrustLens is a three-language, two-target-model evaluation prototype for Indian government scholarship information. Read docs/implementation-context.md before changes. Keep dataset splits by base question, verify claims against official evidence, validate the verifier per language and use held-out remediation. Never fabricate official sources, model results, human labels or successful tests. Keep credentials server-side; distinguish fixtures from live results. Implement one tested milestone at a time.

---

**Success is not the size of the UI or number of agents. Success is an auditable, measured answer to whether reliability differs across languages, with a trustworthy account of what the verifier can and cannot detect.**
