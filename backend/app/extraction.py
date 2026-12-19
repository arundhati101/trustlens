import re
import unicodedata
from collections.abc import Callable, Iterator

import pymupdf as fitz
from .embedding import PASSAGE_LIMIT


def extract(raw: bytes) -> list[str]:
    if not raw.startswith(b"%PDF-"):
        raise ValueError("INVALID_PDF")
    try:
        with fitz.open(stream=raw, filetype="pdf") as pdf:
            if pdf.needs_pass or not pdf.page_count:
                raise ValueError("INVALID_PDF")
            return [unicodedata.normalize("NFC", p.get_text()) for p in pdf]
    except (RuntimeError, ValueError, fitz.FileDataError) as exc:
        raise ValueError("INVALID_PDF") from exc


def chunks(text: str, size: int = 900, overlap: int = 150, *,
           token_count: Callable[[str], int] | None = None) -> Iterator[tuple]:
    if not 0 <= overlap < size:
        raise ValueError("Invalid overlap")
    headings = [(m.start(), m.group().strip()) for m in re.finditer(
        r"(?m)^(?:[A-Z][A-Z &/-]{4,90}|\d+(?:\.\d+)*\.?[ \t]+[^\n]{4,85})$", text)]
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if token_count:
            while token_count(text[start:end]) > PASSAGE_LIMIT:
                if end - start <= 1:
                    raise ValueError("Cannot fit passage into token budget")
                end -= max(1, (end - start) // 5)
        if end < len(text):
            boundary = text.rfind(" ", start + (end - start) // 2, end)
            if boundary > start and (not token_count or token_count(text[start:boundary]) <= PASSAGE_LIMIT):
                end = boundary
        quote = text[start:end]
        if quote.strip():
            section = next((h for pos, h in reversed(headings) if pos <= start), None)
            yield start, end, quote, section
        if end == len(text):
            break
        start = end - min(overlap, (end - start) // 2)
