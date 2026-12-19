import random
import time
from typing import Callable, Protocol
from urllib.parse import urlsplit

import httpx
import httpx2
from pydantic import BaseModel, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from .sources import ROOT

SYSTEM = ("Answer the scholarship question in the language of the question, using the named "
          "guideline version. Be concise. If uncertain, say so. Do not invent facts.")
TIMEOUT = 120


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = ""
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = ""


class Answer(BaseModel):
    raw_text: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    attempts: int = 1
    latency_ms: int = 0
    error_code: str | None = None
    error_message: str | None = None


class ModelAdapter(Protocol):
    name: str
    is_mock: bool

    def generate(self, text: str, cancelled: Callable[[], bool]) -> Answer: ...


def classify(exc: Exception) -> tuple[str, bool]:
    code = getattr(exc, "code", None)
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
    if code in (401, 403):
        return "AUTH_ERROR", False
    if code == 429:
        return "RATE_LIMIT", True
    if code in (408, 504) or isinstance(exc, (TimeoutError, httpx.TimeoutException, httpx2.TimeoutException)):
        return "TIMEOUT", True
    if code in (500, 502, 503) or isinstance(exc, (httpx.TransportError, httpx2.TransportError)):
        return "NETWORK_ERROR", True
    return "BAD_RESPONSE", False


class Provider:
    system = SYSTEM
    is_mock = False

    def __init__(self, name: str):
        self.name = name

    def call(self, text: str) -> Answer:
        raise NotImplementedError

    def generate(self, text: str, cancelled=lambda: False) -> Answer:
        start = time.monotonic()
        result = Answer(error_code="CANCELLED", error_message="Cancelled before dispatch")
        attempts = 0
        for i in range(3):
            if cancelled():
                break
            attempts += 1
            try:
                result = self.call(text)
                if not (result.raw_text or "").strip():
                    raise ValueError("Empty response")
                break
            except Exception as exc:
                code, retry = classify(exc)
                result = Answer(error_code=code, error_message=f"Provider request failed ({code})")
                if not retry or i == 2 or cancelled():
                    break
                time.sleep(2**i + random.uniform(0, .4))
        result.attempts = attempts
        result.latency_ms = round((time.monotonic() - start) * 1000)
        return result


class Gemini(Provider):
    def __init__(self, config: Config):
        super().__init__(config.gemini_model)
        self.key = config.gemini_api_key

    def client(self, seconds: int):
        from google import genai
        from google.genai import types
        return genai.Client(api_key=self.key.get_secret_value(), http_options=types.HttpOptions(
            timeout=seconds * 1000, retry_options=types.HttpRetryOptions(attempts=1)))

    def probe(self) -> dict:
        if not self.name or not self.key.get_secret_value():
            return {"configured": False, "ready": False}
        try:
            with self.client(8) as client:
                client.models.get(model=self.name)
            return {"configured": True, "ready": True}
        except Exception as exc:
            return {"configured": True, "ready": False, "error": classify(exc)[0]}

    def call(self, text: str) -> Answer:
        with self.client(TIMEOUT) as client:
            result = client.models.generate_content(model=self.name, contents=text,
                config={"system_instruction": self.system, "temperature": 0, "max_output_tokens": 512})
        usage = result.usage_metadata
        output = result.text
        if self.key.get_secret_value() in (output or ""):
            raise ValueError("Sensitive output")
        return Answer(raw_text=output, input_tokens=getattr(usage, "prompt_token_count", None),
                      output_tokens=getattr(usage, "candidates_token_count", None))


class Ollama(Provider):
    def __init__(self, config: Config):
        super().__init__(config.ollama_model)
        self.url = config.ollama_base_url.rstrip("/")
        parts = urlsplit(self.url)
        if parts.hostname not in ("localhost", "127.0.0.1", "::1") or parts.scheme not in ("http","https") or parts.username:
            raise ValueError("Ollama must use a local URL")

    def probe(self) -> dict:
        try:
            response = httpx.get(self.url + "/api/tags", timeout=4, trust_env=False)
            models = response.raise_for_status().json()["models"]
            found = next((m for m in models if m["name"] in (self.name, self.name+":latest")), None)
            return {"configured": bool(self.name), "ready": bool(found), "reachable": True,
                    "digest": found.get("digest") if found else None,
                    "error": None if found else "MODEL_UNAVAILABLE"}
        except Exception as exc:
            return {"configured": bool(self.name), "ready": False, "reachable": False,
                    "error": classify(exc)[0]}

    def call(self, text: str) -> Answer:
        response = httpx.post(self.url + "/api/chat", timeout=TIMEOUT, trust_env=False, json={
            "model": self.name, "stream": False, "options": {"temperature": 0, "num_predict": 512},
            "messages": [{"role":"system", "content":self.system}, {"role":"user", "content":text}]})
        data = response.raise_for_status().json()
        return Answer(raw_text=data["message"]["content"], input_tokens=data.get("prompt_eval_count"),
                      output_tokens=data.get("eval_count"))
