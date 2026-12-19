from fastapi import APIRouter, HTTPException
from typing import Literal
from pydantic import BaseModel
from .providers import Answer

from .dataset import Lang, Prompt, Review, Scheme, Split, Variant, read, summary, validate
from .experiments import Experiments, Request, ReviewUpdate
from .knowledge import Knowledge


class Counts(BaseModel):
    base_questions: int
    prompts: int
    scheme_id: dict[Scheme, int]
    language: dict[Lang, int]
    variant: dict[Variant, int]
    split: dict[Split, int]
    review_status: dict[Review, int]


class Availability(BaseModel):
    configured: bool
    ready: bool
    reachable: bool | None = None
    error: str | None = None
    digest: str | None = None


class ResponseRow(Answer):
    run_id: str
    prompt_id: str
    language: Lang
    variant: Variant
    is_mock: bool
    created_at: str


class Progress(BaseModel):
    run_id: str
    split: Split
    provider: str
    model: str
    config: dict
    status: Literal["PENDING", "RUNNING", "CANCELLED", "COMPLETED", "FAILED"]
    created_at: str
    updated_at: str
    is_mock: bool
    total: int
    succeeded: int
    errors: int


class Detail(Progress):
    responses: list[ResponseRow]


def routes(service: Experiments, kb: Knowledge) -> APIRouter:
    api = APIRouter(prefix="/api")

    @api.get("/dataset/summary", response_model=Counts)
    def counts() -> dict:
        return summary(service.questions())

    @api.get("/dataset/questions")
    def questions(scheme_id: Scheme | None = None, language: Lang | None = None,
                  variant: Variant | None = None, split: Split | None = None,
                  review_status: Review | None = None) -> list[Prompt]:
        filters = dict(scheme_id=scheme_id, language=language, variant=variant,
                       split=split, review_status=review_status)
        return [p for p in service.questions() if all(
            value is None or getattr(p, k) == value for k, value in filters.items())]

    @api.patch("/dataset/prompts/{prompt_id}/review")
    def review(prompt_id: str, update: ReviewUpdate) -> Prompt:
        return service.review(prompt_id, update)

    @api.get("/models/status", response_model=dict[str, Availability], response_model_exclude_none=True)
    def providers() -> dict:
        return {k:v.probe() for k,v in service.providers.items()}

    @api.post("/experiments", status_code=202)
    def launch(request: Request) -> dict[str, list[str]]:
        if kb.embeddings.mode != "real":
            raise HTTPException(409, "Real corpus required")
        with kb.connect() as db:
            try:
                validate(read(), db)
            except ValueError as exc:
                raise HTTPException(409, "Dataset needs revalidation") from exc
        return {"run_ids": service.launch(request)}

    @api.get("/experiments", response_model=list[Progress])
    def history() -> list[dict]:
        return service.history()

    @api.get("/experiments/{run_id}", response_model=Detail)
    def detail(run_id: str) -> dict:
        return service.get(run_id)

    @api.post("/experiments/{run_id}/cancel", response_model=Detail)
    def cancel(run_id: str) -> dict:
        return service.cancel(run_id)

    @api.post("/experiments/{run_id}/resume", status_code=202, response_model=Detail)
    def resume(run_id: str) -> dict:
        return service.resume(run_id)

    return api
