import hashlib
from copy import copy
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from typing import Callable, Literal
from uuid import uuid4

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .dataset import LANGS, VARIANTS, Lang, Prompt, Review, Scheme, Split, Variant, read
from .providers import SYSTEM, TIMEOUT, Answer, Config, Gemini, ModelAdapter, Ollama

SCHEMA = """
CREATE TABLE IF NOT EXISTS reviews(
 sequence INTEGER PRIMARY KEY, prompt_id TEXT, status TEXT, edited_text TEXT,
 notes TEXT, reviewer TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS experiments(
 run_id TEXT PRIMARY KEY, split TEXT, provider TEXT, model TEXT, config TEXT,
 status TEXT, created_at TEXT, updated_at TEXT, is_mock INTEGER, total INTEGER);
CREATE TABLE IF NOT EXISTS model_responses(
 run_id TEXT REFERENCES experiments, prompt_id TEXT, language TEXT, variant TEXT,
 raw_text TEXT, latency_ms INTEGER, input_tokens INTEGER, output_tokens INTEGER,
 attempts INTEGER, error_code TEXT, error_message TEXT, created_at TEXT,
 is_mock INTEGER, PRIMARY KEY(run_id,prompt_id));
"""


def now() -> str:
    return datetime.now(UTC).isoformat()


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")
    split: Split
    scheme_id: Scheme | None = None
    languages: list[Lang] = Field(default_factory=lambda: list(LANGS), min_length=1, max_length=3)
    variants: list[Variant] = Field(default_factory=lambda: list(VARIANTS), min_length=1, max_length=3)
    models: list[Literal["gemini", "ollama"]] = Field(min_length=1, max_length=2)
    limit: int = Field(default=9, ge=1, le=540, strict=True)
    pilot: bool = False


class ReviewUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    review_status: Review
    edited_text: str | None = Field(None, min_length=1, max_length=2000)
    reviewer: str = Field(default="local", min_length=1, max_length=64)
    notes: str | None = Field(None, max_length=2000)


class Experiments:
    evaluate_remediation: Callable[[str, dict], None]
    check_remediation: Callable[[dict], None]

    def __init__(self, path: Path, allow_held_out: bool = False):
        self.path = path
        self.allow_held_out = allow_held_out
        config = Config()
        self.providers = {"gemini": Gemini(config), "ollama": Ollama(config)}
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.active: set[str] = set()
        self.lock = Lock()

    @contextmanager
    def db(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys=ON")
            with conn:
                yield conn

    def start(self):
        with self.db() as db:
            db.executescript(SCHEMA)
            db.execute("UPDATE experiments SET status='FAILED',updated_at=? WHERE status IN ('PENDING','RUNNING')", (now(),))

    def questions(self) -> list[Prompt]:
        questions = {p.prompt_id:p for p in read()}
        with self.db() as db:
            for row in db.execute("SELECT * FROM reviews ORDER BY sequence"):
                p = questions[row["prompt_id"]]
                p.review_status = row["status"]
                if row["edited_text"]:
                    p.text = row["edited_text"]
                    p.translation_method = "human edit"
                    p.back_translation_en = p.e5_similarity = None
                    p.back_translation_similarity = None
        return list(questions.values())

    def review(self, pid: str, update: ReviewUpdate) -> Prompt:
        p = next((p for p in self.questions() if p.prompt_id == pid), None)
        if not p:
            raise HTTPException(404, "Unknown prompt")
        if update.edited_text and p.false_premise_claim and p.false_premise_claim not in update.edited_text:
            raise HTTPException(422, "Edited prompt must retain the registered false claim")
        with self.db() as db:
            db.execute("INSERT INTO reviews VALUES(NULL,?,?,?,?,?,?)",
                       (pid, update.review_status, update.edited_text, update.notes, update.reviewer, now()))
        return next(p for p in self.questions() if p.prompt_id == pid)

    def check_split(self, split: str) -> None:
        if split == "test" and not self.allow_held_out:
            raise HTTPException(403, "Held-out experiments are locked during development")

    def get(self, run: str, detail: bool = True) -> dict:
        with self.db() as db:
            row = db.execute("SELECT * FROM experiments WHERE run_id=?", (run,)).fetchone()
            if not row:
                raise HTTPException(404, "Unknown experiment")
            self.check_split(row["split"])
            data = dict(row, is_mock=bool(row["is_mock"]))
            data["config"] = json.loads(row["config"])
            data["config"].pop("prompts")
            data["config"].pop("grounded", None)
            responses = [dict(r, is_mock=bool(r["is_mock"])) for r in db.execute(
                "SELECT * FROM model_responses WHERE run_id=? ORDER BY rowid", (run,))]
            data["succeeded"] = sum(r["error_code"] is None for r in responses)
            data["errors"] = len(responses) - data["succeeded"]
            if detail:
                data["responses"] = responses
            return data

    def history(self) -> list[dict]:
        with self.db() as db:
            ids = db.execute("""SELECT run_id FROM experiments WHERE is_mock=0
                                AND (split='dev' OR ?) ORDER BY created_at DESC""",
                             (self.allow_held_out,)).fetchall()
        return [self.get(r[0], False) for r in ids]

    def launch(self, req: Request) -> list[str]:
        rows = self.selection(req)
        return [self.create(req, rows, key, self.providers[key], digest)
                for key, digest in self.ready(req).items()]

    def selection(self, req: Request) -> list[Prompt]:
        if len(set(req.models)) != len(req.models):
            raise HTTPException(422, "Duplicate provider")
        if req.pilot and (req.limit > 9 or req.split != "dev"):
            raise HTTPException(422, "Pilot allows up to nine development prompts")
        self.check_split(req.split)
        rows = [p for p in self.questions() if p.split == req.split and
                (not req.scheme_id or p.scheme_id == req.scheme_id) and
                p.language in req.languages and p.variant in req.variants][:req.limit]
        if not rows or any(p.review_status == "NEEDS_REVISION" or
                           (not req.pilot and p.review_status != "APPROVED") for p in rows):
            raise HTTPException(409, "Selection requires human approval")
        return rows

    def ready(self, req: Request) -> dict:
        probes = {key:self.providers[key].probe() for key in req.models}
        for key, probe in probes.items():
            if not probe["ready"] or self.providers[key].is_mock:
                raise HTTPException(503, f"{key} unavailable")
        return {key: probe.get("digest") for key, probe in probes.items()}

    def create(self, req: Request, rows: list[Prompt], provider: str,
               adapter: ModelAdapter, digest: str | None = None, *, remediation: dict | None = None) -> str:
        if adapter.is_mock != (provider == "mock"):
            raise ValueError("Adapter isolation violation")
        run = uuid4().hex
        config = dict(request=req.model_dump(), system=SYSTEM, temperature=0, max_tokens=512,
                      timeout=TIMEOUT, max_attempts=3, concurrency=1, digest=digest,
                      prompts=[dict(id=p.prompt_id, text=p.text, lang=p.language, variant=p.variant,
                                    review=p.review_status, document_id=p.document_id) for p in rows])
        if remediation:
            config.update(remediation)
        config["selection_sha256"] = hashlib.sha256(json.dumps(config["prompts"]).encode()).hexdigest()
        with self.db() as db:
            db.execute("INSERT INTO experiments VALUES(?,?,?,?,?,?,?,?,?,?)",
                       (run, req.split, provider, adapter.name, json.dumps(config), "PENDING",
                        now(), now(), adapter.is_mock, len(rows)))
            if remediation:
                db.execute("INSERT INTO remediation_jobs VALUES(?,?,?,'GENERATING',NULL)",
                           (config["evaluation"]["eval_run_id"], run, config["remediation"]["remediation_id"]))
        self.schedule(run, adapter)
        return run

    def schedule(self, run: str, adapter: ModelAdapter):
        with self.lock:
            if run in self.active:
                raise HTTPException(409, "Run still draining")
            with self.db() as db:
                db.execute("UPDATE experiments SET status='PENDING',updated_at=? WHERE run_id=?", (now(),run))
            self.active.add(run)
            self.pool.submit(self.worker, run, adapter)

    def resume(self, run: str, mock: ModelAdapter | None = None) -> dict:
        row = self.get(run)
        adapter = mock if row["is_mock"] else self.providers[row["provider"]]
        if not adapter or adapter.is_mock != row["is_mock"] or adapter.name != row["model"]:
            raise HTTPException(409, "Provider configuration mismatch")
        if row["status"] == "COMPLETED":
            return row
        if "remediation" in row["config"]:
            with self.db() as db:
                snapshot = db.execute("SELECT config FROM experiments WHERE run_id=?", (run,)).fetchone()
            self.check_remediation(json.loads(snapshot[0]))
        if not row["is_mock"]:
            probe = self.providers[row["provider"]].probe()
            if not probe["ready"] or probe.get("digest") != row["config"]["digest"]:
                raise HTTPException(409, "Model unavailable or changed")
        self.schedule(run, adapter)
        return self.get(run)

    def cancel(self, run: str) -> dict:
        with self.db() as db:
            db.execute("""UPDATE experiments SET status='CANCELLED',updated_at=?
                          WHERE run_id=? AND status IN ('RUNNING','PENDING')
                          AND (split='dev' OR ?)""", (now(),run,self.allow_held_out))
        return self.get(run)

    def worker(self, run: str, adapter: ModelAdapter):
        def cancelled() -> bool:
            with self.db() as db:
                return db.execute("SELECT status FROM experiments WHERE run_id=?", (run,)).fetchone()[0] == "CANCELLED"

        final = "FAILED"
        try:
            with self.db() as db:
                db.execute("UPDATE experiments SET status='RUNNING',updated_at=? WHERE run_id=? AND status='PENDING'", (now(),run))
                config = json.loads(db.execute("SELECT config FROM experiments WHERE run_id=?", (run,)).fetchone()[0])
                done = {r[0] for r in db.execute("SELECT prompt_id FROM model_responses WHERE run_id=? AND error_code IS NULL", (run,))}
            if "grounded" in config:
                adapter = copy(adapter)
                adapter.system = config["system"]
            for p in config["prompts"]:
                if cancelled():
                    break
                if p["id"] in done:
                    continue
                try:
                    text = config["grounded"][p["id"]] if "grounded" in config else p["text"]
                    result = adapter.generate(text, cancelled)
                except Exception:
                    result = Answer(error_code="BAD_RESPONSE", error_message="Adapter failed")
                if not result.attempts and cancelled():
                    break
                with self.db() as db:
                    db.execute("""INSERT INTO model_responses VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                        ON CONFLICT(run_id,prompt_id) DO UPDATE SET raw_text=excluded.raw_text,
                        latency_ms=excluded.latency_ms,input_tokens=excluded.input_tokens,
                        output_tokens=excluded.output_tokens, attempts=attempts+excluded.attempts,
                        error_code=excluded.error_code,error_message=excluded.error_message,
                        created_at=excluded.created_at WHERE model_responses.error_code IS NOT NULL""",
                        (run,p["id"],p["lang"],p["variant"],result.raw_text,result.latency_ms,
                         result.input_tokens,result.output_tokens,result.attempts,result.error_code,
                         result.error_message,now(),adapter.is_mock))
                if result.error_code == "AUTH_ERROR":
                    break
            if self.get(run)["succeeded"] == len(config["prompts"]):
                final = "COMPLETED"
        finally:
            with self.lock:
                with self.db() as db:
                    db.execute("UPDATE experiments SET status=?,updated_at=? WHERE run_id=? AND status='RUNNING'", (final,now(),run))
                self.active.discard(run)
        if final == "COMPLETED" and "grounded" in config and not cancelled():
            self.evaluate_remediation(run, config)
