import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from threading import RLock
from typing import Literal

import faiss
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .embedding import Embeddings, QUERY_LIMIT
from .extraction import chunks, extract
from .sources import SCHEMES, Scheme, digest

MARKER = "SYNTHETIC_TEST_FIXTURE"
SCHEMA = """
CREATE TABLE IF NOT EXISTS documents(
 document_id TEXT PRIMARY KEY, scheme_id TEXT UNIQUE, source_filename TEXT,
 source_url TEXT, sha256 TEXT, downloaded_at TEXT, total_pages INTEGER,
 is_synthetic_fixture INTEGER, version TEXT);
CREATE TABLE IF NOT EXISTS pages(
 document_id TEXT REFERENCES documents ON DELETE CASCADE, page_number INTEGER,
 body TEXT, flag TEXT, PRIMARY KEY(document_id,page_number));
CREATE TABLE IF NOT EXISTS chunks(
 chunk_id TEXT PRIMARY KEY, document_id TEXT, page_number INTEGER,
 start INTEGER, end INTEGER, quote TEXT, section TEXT, faiss_id INTEGER UNIQUE,
 FOREIGN KEY(document_id,page_number) REFERENCES pages ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS manifest(model TEXT, checksum TEXT);
"""


class Query(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    query: str = Field(min_length=1, max_length=500)
    language: Literal["en", "hi", "bn", "auto"] = "auto"
    scheme_id: str | None = None
    top_k: int = Field(default=5, ge=1, le=10, strict=True)


def validate(db: sqlite3.Connection, citation: dict) -> None:
    row = db.execute("""SELECT body, total_pages, start, end FROM documents
        JOIN pages USING(document_id) JOIN chunks USING(document_id,page_number)
        WHERE document_id=? AND page_number=? AND chunk_id=?""",
        (citation["document_id"], citation["page_number"], citation["chunk_id"])).fetchone()
    if (not row or not 1 <= citation["page_number"] <= row["total_pages"]
            or not 0 <= row["start"] < row["end"] <= len(row["body"])
            or row["body"][row["start"]:row["end"]] != citation["quote"]):
        raise HTTPException(409, "Citation mismatch")


class Knowledge:
    def __init__(self, path: Path, folder: Path, embeddings: Embeddings):
        self.path = path
        self.folder = folder
        self.index = path.with_suffix(".faiss")
        self.embeddings = embeddings
        self.lock = RLock()

    @contextmanager
    def connect(self):
        with self.lock, closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.executescript(SCHEMA)
            with db:
                yield db

    def load(self, db: sqlite3.Connection):
        meta = db.execute("SELECT * FROM manifest").fetchone()
        count = db.execute("SELECT count(*) FROM chunks").fetchone()[0]
        if not meta or meta["model"] != self.embeddings.key or not self.index.exists():
            return None
        if digest(self.index.read_bytes()) != meta["checksum"]:
            return None
        index = faiss.read_index(str(self.index))
        return index if index.ntotal == count else None

    def store(self, db: sqlite3.Connection, scheme: Scheme) -> str:
        path = self.folder / scheme.source_filename
        old = db.execute("SELECT * FROM documents WHERE scheme_id=?", (scheme.scheme_id,)).fetchone()
        raw = path.read_bytes() if path.exists() else b""
        sha = digest(raw)
        compatible = db.execute("SELECT 1 FROM manifest WHERE model=?", (self.embeddings.key,)).fetchone()
        if old and compatible and old["sha256"] == sha and old["version"] == scheme.version:
            return "UNCHANGED"
        if old:
            db.execute("DELETE FROM documents WHERE document_id=?", (old["document_id"],))
        if not path.exists():
            return "MISSING_OFFICIAL_PDF"
        try:
            pages = extract(raw)
        except ValueError:
            return "INVALID_PDF"
        synthetic = any(MARKER in text for text in pages)
        if synthetic and not self.embeddings.key.startswith("test:"):
            return "FIXTURE_REJECTED"
        sidecar = path.with_suffix(".json")
        provenance = json.loads(sidecar.read_text()) if sidecar.exists() else {}
        verified = provenance.get("sha256") == sha and provenance.get("source_url") == scheme.source_url
        doc = f"{scheme.scheme_id}-{sha}"
        db.execute("INSERT INTO documents VALUES(?,?,?,?,?,?,?,?,?)",
                   (doc, scheme.scheme_id, path.name, None if synthetic else scheme.source_url,
                    sha, provenance.get("downloaded_at") if verified else None,
                    len(pages), synthetic, scheme.version))
        for number, text in enumerate(pages, 1):
            flag = "LOW_TEXT_PAGE" if len(text.strip()) < 30 else None
            db.execute("INSERT INTO pages VALUES(?,?,?,?)", (doc, number, text, flag))
            if not flag:
                for start, end, quote, heading in chunks(text, token_count=self.token_count):
                    db.execute("INSERT INTO chunks VALUES(?,?,?,?,?,?,?,NULL)",
                               (f"{doc}:{number}:{start}", doc, number, start, end, quote, heading))
        return "INGESTED"

    def ingest(self) -> dict:
        with self.connect() as db:
            actions = {s.scheme_id: self.store(db, s) for s in SCHEMES}
            rows = db.execute("SELECT chunk_id,quote FROM chunks ORDER BY chunk_id").fetchall()
            if not rows:
                db.execute("DELETE FROM manifest")
                self.index.unlink(missing_ok=True)
            elif "INGESTED" in actions.values() or self.load(db) is None:
                vectors = self.encode([r["quote"] for r in rows])
                index = faiss.IndexFlatIP(vectors.shape[1])
                index.add(vectors)
                db.execute("UPDATE chunks SET faiss_id=NULL")
                db.executemany("UPDATE chunks SET faiss_id=? WHERE chunk_id=?",
                               enumerate(r["chunk_id"] for r in rows))
                temp = self.index.with_suffix(".tmp")
                faiss.write_index(index, str(temp))
                temp.replace(self.index)
                db.execute("DELETE FROM manifest")
                db.execute("INSERT INTO manifest VALUES(?,?)",
                           (self.embeddings.key, digest(self.index.read_bytes())))
            return {"actions": actions, "chunks": len(rows)}

    def token_count(self, text: str, query: bool = False) -> int:
        try:
            return self.embeddings.token_count(text, query)
        except (OSError, ValueError, RuntimeError) as exc:
            raise HTTPException(503, "Tokenizer unavailable. Check local weights.") from exc

    def encode(self, texts: list[str], query: bool = False):
        try:
            return self.embeddings.encode(texts, query)
        except (OSError, ValueError, RuntimeError) as exc:
            raise HTTPException(503, "Embedding unavailable. Check local weights and configuration.") from exc

    def status(self) -> dict:
        with self.connect() as db:
            index = self.load(db)
            schemes = []
            for s in SCHEMES:
                path = self.folder / s.source_filename
                sha = digest(path.read_bytes()) if path.exists() else None
                doc = db.execute("SELECT * FROM documents WHERE scheme_id=? AND sha256=?",
                                 (s.scheme_id, sha)).fetchone()
                info = s.model_dump()
                info.update(sha256=sha, status="PENDING" if sha else "MISSING_OFFICIAL_PDF")
                if doc:
                    info.update(dict(doc))
                    info["is_synthetic_fixture"] = bool(doc["is_synthetic_fixture"])
                    info["low_text_pages"] = [r[0] for r in db.execute(
                        "SELECT page_number FROM pages WHERE document_id=? AND flag IS NOT NULL",
                        (doc["document_id"],))]
                    info["chunks"] = db.execute("SELECT count(*) FROM chunks WHERE document_id=?",
                                                (doc["document_id"],)).fetchone()[0]
                    info["status"] = "INDEXED" if index and info["chunks"] else "NOT_INDEXED"
                schemes.append(info)
            return {"schemes": schemes, "vectors": index.ntotal if index else 0,
                    "embedder": self.embeddings.key.split(":")[0]}

    def retrieve(self, request: Query) -> list[dict]:
        if request.scheme_id is not None and request.scheme_id not in {s.scheme_id for s in SCHEMES}:
            raise HTTPException(404, "Unknown scheme")
        with self.connect() as db:
            index = self.load(db)
            if index is None:
                raise HTTPException(409, "Index missing or inconsistent. Run ingestion.")
            for doc in db.execute("SELECT * FROM documents"):
                path = self.folder / doc["source_filename"]
                if not path.exists() or digest(path.read_bytes()) != doc["sha256"]:
                    raise HTTPException(409, "Sources changed. Run ingestion.")
            if self.token_count(request.query, query=True) > QUERY_LIMIT:
                raise HTTPException(422, "Query exceeds the 512-token limit. Shorten the query.")
            scores, ids = index.search(self.encode([request.query], True), index.ntotal)
            results = []
            for score, number in zip(scores[0], ids[0]):
                row = db.execute("""SELECT * FROM chunks JOIN documents USING(document_id)
                                    WHERE faiss_id=?""", (int(number),)).fetchone()
                if not row:
                    raise HTTPException(409, "Index mapping mismatch")
                if request.scheme_id and row["scheme_id"] != request.scheme_id:
                    continue
                item = dict(row, score=float(score), is_synthetic_fixture=bool(row["is_synthetic_fixture"]))
                validate(db, item)
                results.append(item)
                if len(results) == request.top_k:
                    break
            return results

    def router(self) -> APIRouter:
        api = APIRouter(prefix="/api")
        api.get("/schemes")(self.status)
        api.get("/ingestion")(self.status)
        api.post("/ingestion")(self.ingest)
        api.post("/retrieve")(self.retrieve)
        return api
