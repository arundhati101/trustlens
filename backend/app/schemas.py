from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

Language = Literal["en", "hi", "bn"]


class FixtureRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    language: Language


class FixtureResponse(FixtureRequest):
    id: str
    created_at: datetime
    mode: Literal["fixture"] = "fixture"
    model_id: Literal["fixture-v1"] = "fixture-v1"
    prompt: str
    answer: str
