# TrustLens demo · 4 minutes 45 seconds

Record the saved dev pilot on loopback. Use a legible browser zoom, captions and a clean desktop. Preload both v3 runs and the historical guideline. Keep the caption **Exploratory dev pilot · pre-04 · 1 base question · automated results** visible during results. The narration leaves time for clicks and short reading pauses. Use the timecodes as edit points. Neither presenter should start a new experiment or submit an annotation.

## 0:00–0:30 · Problem introduction

**Screen.** Show the title and both team members' names. Bring up the English and Hindi baseline answers.

**Presenter 1.** “What should a student link to their bank account for a scholarship? In one English answer, the model says Aadhaar. In Hindi, it says PAN. The official guideline mentions two things, Aadhaar and a mobile number. If you only saw one answer, how would you know what was missing? We're the team behind TrustLens, and that's the question we set out to investigate.”

## 0:30–1:00 · TrustLens solution

**Screen.** Open Evidence search. Show the 243 indexed passages. Select the pre-matric scheme and search for “Aadhaar and mobile number”. Use the saved case reference if the first result differs.

**Presenter 1.** “TrustLens checks model answers against four historical scholarship documents from India's Ministry of Tribal Affairs. We preserve the source page behind each passage. Here we can search the same collection in English, Hindi or Bengali. A similarity score helps us locate a passage. We still have to check what the passage actually says and whether the answer covers the rule.”

## 1:00–1:45 · Running an experiment

**Screen.** In Run evaluation show Ollama, dev, pre, all three languages and variants, limit nine and deterministic verification. Point to the completed baseline in Run activity. Label the transition “Previously recorded run”.

**Presenter 2.** “Here is how we configured our experiment. We selected the local Llama model through Ollama and kept the split on development. One question appears in three languages. Each language gets a direct question, a paraphrase and a version with a false assumption. That gives us nine prompts. The runner saves each answer so we can resume interrupted work or evaluate the same output again. We're opening a completed run now. The full dataset contains sixty base questions, but every result you're about to see comes from just one.”

## 1:45–2:30 · Multilingual comparison

**Screen.** In Overview choose `v3-baseline-pre04`. Show the result cards, language rows and verdict distribution. Switch to `v3-rem-pre04`. Highlight the missing binary decision.

**Presenter 2.** “With the frozen verifier, none of the nine baseline replies passed. The answers covered an average of sixteen point six seven percent of the required facts. Now look at the run where the model received official passages. Four answers passed, four failed and one was indeterminate. So the displayed fifty percent means four out of eight evaluable answers. For language parity we need complete sets across all three languages. Only two sets qualified. The observed gap is large, but two sets cannot tell us how these models perform across a whole language.”

## 2:30–3:15 · Failure detection and evidence

**Screen.** Choose the baseline in Failure explorer. Select **Show verdicts & failures**, then `pre-04:hi:canonical`. Show the PAN claim and the page 3 reference. Switch to the grounded Bengali canonical case.

**Presenter 1.** “Let's inspect a failure. The Hindi baseline names PAN. We can read the original answer, see the extracted claim and follow the link to page three. The rule refers to Aadhaar and a mobile number. Now look at Bengali. In two grounded replies the model used this spelling of Aadhaar. The verifier marked the fact missing. A fluent reviewer needs to decide whether the answer conveys that fact. This is why we preserve the original text and keep independent review separate from automated verdicts.”

**Pause.** Zoom in on “আদাহার” and the missing-fact label.

## 3:15–4:15 · Remediation and measured results

**Screen.** Open Remediation & validation. Inspect `rem-dev-v1`, select the v3 baseline and grounded run, then expand the nine pairs. Cut to the saved v2 and v3 grounded results side by side. Highlight the citation label.

**Presenter 2.** “The frozen remediation gives the model five validated passages from the same scheme. It asks for an answer in the requested language and for a correction if the question assumes something false. With the same v3 verifier on both runs, four failures became passes. Four stayed failures. One became indeterminate. There were no regressions, although no baseline answer had passed. Mean fact coverage increased from sixteen point six seven to eighty-three point three three percent.

“We also discovered a problem in the evaluator. The earlier verifier counted Latin citation IDs as part of the answer. We replayed exactly the same grounded replies after validating and separating those labels. Language drift flags fell from five to one. That change came from the verifier. The model never rewrote those answers.”

## 4:15–4:45 · Impact and conclusion

**Screen.** Show 0/150 and unavailable calibration metrics. End with the project title, team credits and repository link. Hold the closing frame for three seconds.

**Presenter 1.** “We want developers to see which facts a student might miss, and where the evaluator itself needs checking. We still need fifty independent reviews per language. Precision and recall remain unknown. Our next step is a full two-model comparison with the held-out questions kept separate from development. For now, every pilot finding is open to inspection, down to the original answer and source page.”
