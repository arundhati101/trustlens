import hashlib
import re
from functools import cached_property
from typing import Protocol

import numpy as np

PASSAGE_LIMIT = 448
QUERY_LIMIT = 512


def prefixed(text: str, query: bool = False) -> str:
    return ("query: " if query else "passage: ") + text


class Encoder(Protocol):
    def encode(self, texts: list[str]) -> np.ndarray: ...


class TestEncoder:
    def encode(self, texts: list[str]) -> np.ndarray:
        vectors = np.zeros((len(texts), 512), dtype="float32")
        for vector, text in zip(vectors, texts):
            for word in re.findall(r"\S+", text.casefold()):
                vector[int(hashlib.sha256(word.encode()).hexdigest(), 16) % 512] += 1
        return vectors


class Embeddings:
    def __init__(self, model: str, mode: str):
        self.model = model
        self.mode = mode
        self.key = f"{mode}:{model}:v2-{PASSAGE_LIMIT}"
        self.encoder: Encoder | None = TestEncoder() if mode == "test" else None

    @cached_property
    def tokenizer(self):
        from transformers import AutoTokenizer
        return AutoTokenizer.from_pretrained(self.model, local_files_only=True)

    def token_count(self, text: str, query: bool = False) -> int:
        value = prefixed(text, query)
        if self.mode == "test":
            return len(value.split())
        return len(self.tokenizer.encode(value, add_special_tokens=True, truncation=False))

    def encode(self, texts: list[str], query: bool = False) -> np.ndarray:
        if self.encoder is None:
            from sentence_transformers import SentenceTransformer
            self.encoder = SentenceTransformer(self.model, device="cpu", local_files_only=True)
        vectors = np.asarray(self.encoder.encode([prefixed(t, query) for t in texts]), dtype="float32")
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        if not np.isfinite(norms).all() or (norms == 0).any():
            raise ValueError("Invalid embedding")
        return np.ascontiguousarray(vectors / norms)
