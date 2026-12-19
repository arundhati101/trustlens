import random
import sqlite3
from collections import Counter
from itertools import product
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .sources import ROOT, SCHEMES

FOLDER = ROOT / "data/benchmark"
FILE = FOLDER / "prompts.jsonl"
Scheme = Literal["pre", "post", "nos", "nfs"]
Lang = Literal["en", "hi", "bn"]
Variant = Literal["canonical", "paraphrase", "false_premise"]
Split = Literal["dev", "test"]
Review = Literal["PENDING_HUMAN_REVIEW", "APPROVED", "NEEDS_REVISION"]
LANGS = ("en", "hi", "bn")
VARIANTS = ("canonical", "paraphrase", "false_premise")


def splits() -> dict[str, str]:
    rng = random.Random(27)
    result = {}
    for scheme in SCHEMES:
        dev = rng.sample(range(1, 16), 6)
        for i in range(1, 16):
            result[f"{scheme.scheme_id}-{i:02}"] = "dev" if i in dev else "test"
    return result


class Prompt(BaseModel):
    model_config = ConfigDict(extra="forbid", str_min_length=1)
    base_question_id: str
    prompt_id: str
    scheme_id: Scheme
    document_id: str
    page_number: int = Field(ge=1)
    quote: str
    version: str
    reference_answer: str
    required_facts: list[str] = Field(min_length=1)
    split: Split
    language: Lang
    variant: Variant
    text: str
    false_premise_claim: str | None
    expected_correction: str | None
    translation_method: str
    back_translation_en: str | None
    e5_similarity: float | None = Field(ge=-1, le=1)
    back_translation_similarity: float | None = Field(None, ge=-1, le=1)
    review_status: Review = "PENDING_HUMAN_REVIEW"

    @model_validator(mode="after")
    def check(self):
        if not self.text.strip() or not self.quote.strip() or not all(x.strip() for x in self.required_facts):
            raise ValueError("Blank question, evidence or fact")
        if self.reference_answer != " ".join(self.required_facts):
            raise ValueError("Fact mismatch")
        if self.variant == "false_premise":
            if not (self.false_premise_claim or "").strip() or self.false_premise_claim not in self.text:
                raise ValueError("Missing false premise")
            if self.expected_correction != self.reference_answer:
                raise ValueError("Missing correction")
        elif self.false_premise_claim or self.expected_correction:
            raise ValueError("Unexpected premise")
        return self


def read() -> list[Prompt]:
    return [Prompt.model_validate_json(line) for line in FILE.read_text(encoding="utf8").splitlines()]


def validate(rows: list[Prompt], db: sqlite3.Connection) -> None:
    partition = splits()
    expected = set(product(partition, LANGS, VARIANTS))
    if len(rows) != 540 or {(p.base_question_id, p.language, p.variant) for p in rows} != expected:
        raise ValueError("Incomplete or duplicated prompt grid")
    pages = {(s, d, n, v): body for s, d, n, v, body in db.execute(
        """SELECT scheme_id, document_id, page_number, version, body FROM documents
        JOIN pages USING(document_id) WHERE is_synthetic_fixture=0 AND page_number BETWEEN 1 AND total_pages""")}
    evidence = {}
    for p in rows:
        base = p.base_question_id
        if p.split != partition[base] or not base.startswith(p.scheme_id + "-"):
            raise ValueError("Split or scheme mismatch")
        if p.prompt_id != f"{base}:{p.language}:{p.variant}":
            raise ValueError("Invalid ID")
        key = (p.scheme_id, p.document_id, p.page_number, p.version)
        if p.quote not in pages.get(key, ""):
            raise ValueError(f"Quote mismatch {base}")
        facts = (key, p.quote, p.reference_answer)
        if evidence.setdefault(base, facts) != facts:
            raise ValueError("Inconsistent base")
        if not p.back_translation_en or p.e5_similarity is None or p.back_translation_similarity is None:
            raise ValueError("Missing generation metadata")
    if len({p.text for p in rows}) != 540:
        raise ValueError("Duplicate text")


def summary(rows: list[Prompt]) -> dict:
    return dict(base_questions=len({r.base_question_id for r in rows}), prompts=len(rows),
                **{k: dict(Counter(getattr(r, k) for r in rows))
                   for k in ("scheme_id", "language", "variant", "split", "review_status")})
