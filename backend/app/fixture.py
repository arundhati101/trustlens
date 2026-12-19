from datetime import UTC, datetime
from uuid import uuid4

from .schemas import FixtureRequest, FixtureResponse, Language

SAMPLES: dict[Language, tuple[str, str]] = {
    "en": ("What language is this question in?", "This question is in English."),
    "hi": ("यह प्रश्न किस भाषा में है?", "यह प्रश्न हिंदी में है।"),
    "bn": ("এই প্রশ্নটি কোন ভাষায় লেখা?", "এই প্রশ্নটি বাংলায় লেখা।"),
}


class FixtureAdapter:
    async def generate(self, request: FixtureRequest) -> FixtureResponse:
        prompt, answer = SAMPLES[request.language]
        return FixtureResponse(
            id=uuid4().hex,
            created_at=datetime.now(UTC),
            language=request.language,
            prompt=prompt,
            answer=answer,
        )
