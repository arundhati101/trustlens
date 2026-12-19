from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import Column, Integer, MetaData, String, Table, URL, create_engine, select

from .fixture import FixtureAdapter
from .schemas import FixtureRequest, FixtureResponse

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TRUSTLENS_", env_file=ROOT / ".env")
    db: Path = Path("artifacts/fixtures.sqlite3")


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

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        path.parent.mkdir(parents=True, exist_ok=True)
        metadata.create_all(engine)
        try:
            yield
        finally:
            engine.dispose()

    api = FastAPI(title="TrustLens", lifespan=lifespan)

    @api.get("/api/health")
    def health():
        with engine.connect() as conn:
            conn.execute(select(checks.c.sequence).limit(1))
        return {"status": "ok", "mode": "fixture"}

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
