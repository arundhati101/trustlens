"""Build once from sentence ranges in the four PSV files. Re-run to audit."""
import argparse
import re

from .app.dataset import FILE, FOLDER, LANGS, VARIANTS, Prompt, read, splits, summary, validate
from .app.extraction import extract
from .app.main import app
from .app.sources import SCHEMES, digest


def span(page: str, selector: str) -> str:
    words = list(re.finditer(r"\S+", page))
    flat = " ".join(m.group() for m in words)
    sentences = re.split(r"(?<=[.!?]) +", flat)
    ids = list(map(int, selector.split("-")))
    start = sum(len(s.split()) for s in sentences[:ids[0]])
    end = sum(len(s.split()) for s in sentences[:ids[-1]+1])
    return page[words[start].start():words[end-1].end()]


def build(db, folder):
    partition = splits()
    alternatives = {key: texts for key, *texts in (line.split("|") for line in
        (FOLDER / "paraphrases.psv").read_text(encoding="utf8").splitlines())}
    for scheme in SCHEMES:
        sid = scheme.scheme_id
        raw = (folder / scheme.source_filename).read_bytes()
        doc = db.execute("SELECT document_id FROM documents WHERE scheme_id=? AND sha256=?",
                         (sid, digest(raw))).fetchone()[0]
        pages = extract(raw)
        title = f"{scheme.official_name} ({scheme.version})"
        lines = (FOLDER / f"{sid}.psv").read_text(encoding="utf8").splitlines()
        for i, line in enumerate(lines, 1):
            selector, en, hi, bn, gloss, answer, *claims = line.split("|")
            number, indices = selector.split(".")
            quote = span(pages[int(number)-1], indices)
            base = f"{sid}-{i:02}"
            facts = answer.split(";")
            direct = [en+"?", hi+"?", bn+"?"]
            alternate = [f"Could you explain {gloss} under these rules?", *alternatives[base]]
            false = [f"I heard that {claims[0]}. Is that correct? {direct[0]}",
                     f"मैंने सुना कि {claims[1]}। क्या यह सही है? {direct[1]}",
                     f"শুনেছি {claims[2]}। এটা কি ঠিক? {direct[2]}"]
            for j, (variant, prompts) in enumerate(zip(VARIANTS, [direct, alternate, false])):
                back = [f"Please tell me {gloss}?", f"Under the guidelines, could you tell me {gloss}?",
                        f"I heard that {claims[0]}. Is this right? Please explain {gloss}."][j]
                for k, lang in enumerate(LANGS):
                    yield Prompt(base_question_id=base, prompt_id=f"{base}:{lang}:{variant}",
                        language=lang, variant=variant, scheme_id=sid, version=scheme.version,
                        document_id=doc, page_number=int(number), quote=quote, split=partition[base],
                        required_facts=facts, reference_answer=" ".join(facts),
                        text=f"{title}\n{prompts[k]}",
                        false_premise_claim=claims[k] if j == 2 else None,
                        expected_correction=" ".join(facts) if j == 2 else None,
                        translation_method="LLM parallel authoring + templates; aligned English gloss",
                        back_translation_en=back if k else prompts[0], e5_similarity=None)


def main(create: bool):
    kb = app.state.kb
    with kb.connect() as db:
        draft = list(build(db, kb.folder))
        if create:
            if FILE.exists():
                raise FileExistsError(FILE)
            texts = [p.text.split("\n", 1)[1] for p in draft]
            glosses = [p.back_translation_en for p in draft]
            unique = list(dict.fromkeys(texts + glosses))
            vectors = dict(zip(unique, kb.encode(unique, query=True), strict=True))
            for i, p in enumerate(draft):
                source = vectors[texts[i-i%3]]
                p.e5_similarity = round(float((vectors[texts[i]] @ source).clip(-1, 1)), 6)
                p.back_translation_similarity = round(float((vectors[glosses[i]] @ source).clip(-1, 1)), 6)
            validate(draft, db)
            with FILE.open("x", encoding="utf8") as out:
                for p in draft:
                    out.write(p.model_dump_json() + "\n")
        rows = read()
        validate(rows, db)
        for expected, saved in zip(draft, rows, strict=True):
            if expected.model_copy(update={"e5_similarity": saved.e5_similarity,
                    "back_translation_similarity": saved.back_translation_similarity}) != saved:
                raise ValueError(saved.prompt_id)
        print(summary(rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--create", action="store_true")
    main(parser.parse_args().create)
