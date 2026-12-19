from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from fastapi.middleware.cors import CORSMiddleware
from .knowledge import Knowledge
from .embedding import Embeddings
from .sources import DOCUMENTS

from fastapi import FastAPI
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import Column, Integer, MetaData, String, Table, URL, create_engine, select

from .fixture import FixtureAdapter
from .experiments import Experiments
from .phase2 import routes
from .eval_api import Evaluations
from .remediation import Remediations
from .phase4_api import phase4
from .schemas import FixtureRequest, FixtureResponse

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TRUSTLENS_", env_file=ROOT / ".env", extra="ignore")
    db: Path = Path("artifacts/fixtures.sqlite3")
    documents: Path = DOCUMENTS
    model: str = str(ROOT / "artifacts/e5")
    embedder: Literal["real", "test"] = "real"
    allow_held_out: bool = False


metadata = MetaData()
checks = Table(
    "fixture_checks", metadata,
    Column("sequence", Integer, primary_key=True),
    Column("payload", String, nullable=False),
)


def create_app(settings: Settings) -> FastAPI:
    path = ROOT / settings.db
    engine = create_engine(URL.create("sqlite", database=str(path)))
    adapter = FixtureAdapter()
    service = Experiments(path.with_suffix(".experiments.sqlite3"), settings.allow_held_out)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        path.parent.mkdir(parents=True, exist_ok=True)
        metadata.create_all(engine)
        service.start()
        evaluations.initialize()
        remediation.initialize()
        try:
            yield
        finally:
            service.pool.shutdown(wait=True)
            engine.dispose()

    api = FastAPI(title="TrustLens", lifespan=lifespan)
    api.add_middleware(CORSMiddleware, allow_origins=[
        "http://127.0.0.1:5173", "http://localhost:5173"],
        allow_methods=["GET", "POST", "PATCH"], allow_headers=["Content-Type"])
    kb = Knowledge(path.with_suffix(f".{settings.embedder}.sqlite3"),
                   ROOT / settings.documents, Embeddings(settings.model, settings.embedder))
    api.state.kb = kb
    api.include_router(kb.router())
    api.state.experiments = service
    api.include_router(routes(service, kb))
    evaluations = Evaluations(service, kb)
    api.state.evaluations = evaluations
    api.include_router(evaluations.router())
    remediation = Remediations(evaluations)
    api.include_router(phase4(remediation))

    @api.get("/api/health")
    def health():
        with engine.connect() as conn:
            conn.execute(select(checks.c.sequence).limit(1))
        registry = kb.status()
        indexed = sum(s.get("chunks", 0) for s in registry["schemes"] if s["status"] == "INDEXED")
        vectors = registry["vectors"]
        return {
            "status": "ok",
            "mode": "fixture" if settings.embedder == "test" else "real",
            "index_ready": vectors > 0 and indexed == vectors,
            "vectors": vectors,
        }

    @api.get("/api/models")
    def models():
        return [{"id": "fixture-v1", "mode": "fixture", "ready": True}]

    @api.get("/api/datasets")
    def datasets():
        return []

    @api.post("/api/fixtures", status_code=201)
    async def generate(request: FixtureRequest) -> FixtureResponse:
        result = await adapter.generate(request)
        with engine.begin() as conn:
            conn.execute(checks.insert().values(payload=result.model_dump_json()))
        return result

    @api.get("/api/fixtures")
    def history() -> list[FixtureResponse]:
        query = select(checks.c.payload).order_by(checks.c.sequence.desc()).limit(20)
        with engine.connect() as conn:
            return [FixtureResponse.model_validate_json(row) for row in conn.scalars(query)]

    return api


app = create_app(Settings())
