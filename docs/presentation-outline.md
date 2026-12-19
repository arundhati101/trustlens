# TrustLens presentation outline

GHCI 27, Break the Machine. B.Tech final-year defense. Use a persistent caption on result slides reading **Exploratory dev pilot, pre-04, one base question, automated scoring**. Use the [audit record](phase5-qa.md) and [v3 case analysis](verifier-v3.md) for speaker preparation.

## Slide 1. TrustLens

**Stress-Testing GenAI for Linguistic Equity**

We are the two developers behind TrustLens. We test whether scholarship advice stays accurate when the language of the question changes.

Show the same bank account question in English, हिन्दी and বাংলা. Each presenter introduces themselves by name and describes their own contribution.

## Slide 2. A short answer can leave out a requirement

A student asks what they need to link to their bank account. The English baseline replies “Aadhaar Number.” The guideline also mentions a mobile number.

Show the excerpt beside the highlighted line on physical page 3 of [pre.pdf](https://tribal.nic.in/downloads/guidelines/pre-matric/guidelines-Pre-matric-17-Oct-2022.pdf#page=3).

## Slide 3. What could a student miss?

The Hindi baseline names PAN. The English response omits a condition. A student who follows either answer could prepare the wrong information.

Show the two original answers with the relevant terms highlighted. Describe the risk as a plausible consequence. This pilot did not track real applicants or lost benefits.

## Slide 4. TrustLens compares answers against official pages

We keep the question's meaning fixed across languages and vary the phrasing. We save each answer so a reviewer can trace a claim to a passage and inspect any missing fact.

Show a failure explorer case with one claim, one missing condition and its source link.

## Slide 5. A citation changed the score

V2 counted Latin document IDs as answer text. V3 checks labels such as `[doc_id p.3, III]` against SQLite before excluding them from claim and script analysis. Drift flags fell from 5/9 to 1/9 on identical grounded replies.

Show a Hindi sentence with a muted citation label. In a separate inset show the same-model judge check. Llama supported 19/19 baseline claims while deterministic v2 supported 5/19. This flags a risk of self-judging bias. Human calibration remains pending.

## Slide 6. How an answer reaches the dashboard

The backend stores source pages separately from raw model answers. Every evaluation links to the original response. Human reviewers record their decisions independently.

Use the [architecture diagram](../README.md#architecture). Trace one path through retrieval, generation, verification and the React case view. Show the separate human annotation table.

## Slide 7. Which components use AI?

`intfloat/multilingual-e5-small` embeds questions and evidence. FAISS ranks normalized vectors. LangGraph coordinates verification. The Ollama and Gemini adapters share a model interface.

Show the pilot configuration prominently. Ollama ran `llama3:latest`. The v3 comparison uses deterministic E5 checks. Gemini remains available through its adapter for future cross-family evaluation.

## Slide 8. One base question produces nine prompts

The benchmark has 60 questions across four schemes. Three languages and three variants produce 540 prompts per model. Grouping by base question keeps all translations and variants together. Dev has 216 prompts and held-out test has 324. The planned two-model baseline totals 1,080 responses.

Show a three-by-three language and variant grid. Group the nine measures as follows.

- Answer quality covers success, hallucination, unsupported claims and required-fact completeness.
- Robustness covers parity, adversarial breaks and false-premise correction.
- Risk and calibration cover critical failures and verifier precision/recall against human judgments.

## Slide 9. What the baseline missed

**Exploratory dev pilot, one question.** The v3 baseline passed 0/9. Mean fact coverage reached 16.67%. One response contradicted a rule and one received critical severity. The verifier flagged drift in 2/9 replies.

Show the nine baseline outcomes with the English omission and Hindi PAN example. Explain that the 540-prompt run per target remains pending.

## Slide 10. Four failures became passes with evidence

Compare `v3-baseline-pre04` and `v3-rem-pre04` under the same verifier. Mean coverage rose from 16.67% to 83.33%. Success rose from 0/9 to 4/8 evaluable responses. Hallucination and critical failure rates each changed from 1/9 to 0/8.

Show four fixed, zero regressed, four unchanged failures and one indeterminate. No baseline answer passed. Two Bengali responses contain “আদাহার”, which the verifier missed. Only two complete language triplets contribute to the 100 percentage point gap. Inspect those spellings with fluent reviewers.

## Slide 11. What can we responsibly claim?

We tested one question against historical 2022–2023 circulars from one ministry. The dashboard shows 0/150 independent reviews. Precision, recall and F1 are null. The pilot cannot establish model accuracy across languages or current eligibility rules.

Show the empty calibration panel. Explain that reviewers will label 50 distinct responses per language before final reporting. Early estimates, if any, remain provisional.

## Slide 12. What comes next?

Fluent reviewers will first check translations. We plan to compare model families on the complete benchmark and evaluate held-out responses only after the freeze. Independent annotations will help distinguish model failures from verifier mistakes.

End with the original bank account question and its source page. The pilot showed why reviewers need to inspect both the advice and how the system graded it.
