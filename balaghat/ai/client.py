"""عميل Gemini: ذاكرة مؤقتة، حدود طلبات، إعادة محاولة، وتحقق من كل رد بـ Pydantic.

لا يوجد أي رد بديل أو وهمي: إن فشل الطلب يُرفع خطأ واضح ويقرر المتصل ماذا يعرض.
"""
from __future__ import annotations

import hashlib
import json
import logging
import random
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Generic, Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from ..settings import GeminiConfig
from .cache import MinuteLimiter, ResponseCache
from .errors import (BadRequest, ContentBlocked, GeminiError, InvalidApiKey, InvalidModelResponse, LocalDailyLimit,
                     MissingApiKey, ModelNotFound, NetworkError, QuotaExhausted, RateLimited, RequestTimeout,
                     SdkMissing, ServerError)
from .images import PreparedImage
from .prompts import PROMPT_VERSION
from .schemas import gemini_schema

log = logging.getLogger("balaghat.gemini")
T = TypeVar("T", bound=BaseModel)

_KEY_PATTERN = re.compile(r"AIza[0-9A-Za-z_\-]{10,}|AQ\.[0-9A-Za-z_\-]{10,}")


def redact(text: object, api_key: str = "") -> str:
    """يحذف المفتاح من أي نص قبل تسجيله أو عرضه."""
    s = str(text)
    if api_key:
        s = s.replace(api_key, "***")
    return _KEY_PATTERN.sub("***", s)


@dataclass(frozen=True)
class Turn:
    role: str                                  # user أو model
    text: str
    images: tuple[PreparedImage, ...] = ()


@dataclass(frozen=True)
class RawResponse:
    text: str
    finish_reason: str = "STOP"
    block_reason: str = ""
    prompt_tokens: int = 0
    output_tokens: int = 0


@dataclass(frozen=True)
class GeminiResult(Generic[T]):
    data: T
    model: str
    cached: bool
    latency_ms: int = 0
    prompt_tokens: int = 0
    output_tokens: int = 0


class Transport(Protocol):
    def send(self, config: GeminiConfig, system: str, turns: list[Turn], schema: dict) -> RawResponse: ...


def map_api_error(exc: Exception, api_key: str = "") -> GeminiError:
    """يحوّل أخطاء المكتبة والشبكة إلى أخطاء المشروع."""
    if isinstance(exc, GeminiError):
        return exc
    detail = redact(getattr(exc, "message", None) or exc, api_key)[:500]
    code = getattr(exc, "code", None)
    low = f"{detail} {getattr(exc, 'status', '')}".lower()
    if isinstance(code, int):
        if code == 429:
            m = re.search(r"retry(?:delay)?\D{0,12}(\d+(?:\.\d+)?)\s*s", redact(exc, api_key), re.I)
            wait = float(m.group(1)) if m else None
            if "perday" in redact(exc, api_key).lower().replace(" ", "").replace("_", ""):
                return QuotaExhausted(detail)
            return RateLimited(detail, retry_after=wait)
        if code in (401, 403) or (code == 400 and "api key" in low.replace("_", " ")):
            return InvalidApiKey(detail)
        if code == 404:
            return ModelNotFound(detail)
        if code in (408, 504):
            return RequestTimeout(detail)
        if code >= 500:
            return ServerError(detail)
        return BadRequest(detail)
    name = type(exc).__name__.lower()
    if isinstance(exc, TimeoutError) or "timeout" in name:
        return RequestTimeout(detail)
    if isinstance(exc, (ConnectionError, OSError)) or any(k in name for k in ("connect", "network", "protocol", "proxy", "readerror", "writeerror")):
        return NetworkError(detail)
    return GeminiError(detail)


class GenAITransport:
    """الاتصال الفعلي عبر المكتبة الرسمية google-genai (الإصدار 3)."""

    def __init__(self) -> None:
        self._client = None
        self._client_key: tuple | None = None

    @staticmethod
    def build_config(config: GeminiConfig, system: str, schema: dict) -> dict:
        cfg: dict = {
            "system_instruction": system,
            "response_mime_type": "application/json",
            "response_json_schema": schema,
            "max_output_tokens": config.max_output_tokens,
        }
        # توصي Google بعدم تغيير temperature مع Gemini 3 فأحدث، لذلك لا تُرسل هنا.
        if config.thinking_level:
            cfg["thinking_config"] = {"thinking_level": config.thinking_level}
        return cfg

    def _get_client(self, config: GeminiConfig):
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            raise SdkMissing(str(exc)) from exc
        key = (config.api_key, config.timeout_s)
        if self._client is None or self._client_key != key:
            self._client = genai.Client(api_key=config.api_key,
                                        http_options=types.HttpOptions(timeout=config.timeout_s * 1000))  # ملّي ثانية
            self._client_key = key
        return self._client, types

    def send(self, config: GeminiConfig, system: str, turns: list[Turn], schema: dict) -> RawResponse:
        client, types = self._get_client(config)
        try:
            contents = []
            for t in turns:
                parts = [types.Part.from_bytes(data=i.data, mime_type=i.mime_type) for i in t.images]
                if t.text:
                    parts.append(types.Part.from_text(text=t.text))
                contents.append(types.Content(role=t.role, parts=parts))
            response = client.models.generate_content(
                model=config.model, contents=contents,
                config=types.GenerateContentConfig(**self.build_config(config, system, schema)))
        except Exception as exc:  # noqa: BLE001 — تُحوَّل كلها إلى أخطاء المشروع
            raise map_api_error(exc, config.api_key) from None
        return self.parse(response)

    @staticmethod
    def parse(response) -> RawResponse:
        def name(value) -> str:
            return str(getattr(value, "name", value) or "")

        candidates = getattr(response, "candidates", None) or []
        feedback = getattr(response, "prompt_feedback", None)
        usage = getattr(response, "usage_metadata", None)
        return RawResponse(
            text=(getattr(response, "text", None) or "") if candidates else "",
            finish_reason=name(getattr(candidates[0], "finish_reason", "")) if candidates else "",
            block_reason=name(getattr(feedback, "block_reason", "")) if feedback else "",
            prompt_tokens=int(getattr(usage, "prompt_token_count", 0) or 0),
            output_tokens=int(getattr(usage, "candidates_token_count", 0) or 0)
            + int(getattr(usage, "thoughts_token_count", 0) or 0),
        )


_BLOCKING = {"SAFETY", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII", "RECITATION", "IMAGE_SAFETY"}


@dataclass
class GeminiClient:
    config: GeminiConfig
    cache: ResponseCache
    transport: Transport = field(default_factory=GenAITransport)
    limiter: MinuteLimiter | None = None
    sleep: Callable[[float], None] = time.sleep

    def __post_init__(self) -> None:
        if self.limiter is None:
            self.limiter = MinuteLimiter(self.config.requests_per_minute, sleep=self.sleep)

    def set_model(self, model: str) -> None:
        self.config = replace(self.config, model=model)

    def cache_key(self, task: str, system: str, turns: list[Turn], schema: dict) -> str:
        body = json.dumps({
            "v": PROMPT_VERSION, "task": task, "model": self.config.model, "thinking": self.config.thinking_level,
            "system": system, "schema": schema,
            "turns": [{"role": t.role, "text": t.text, "images": [i.sha256 for i in t.images]} for t in turns],
        }, ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(body.encode("utf-8")).hexdigest()

    def generate(self, *, task: str, system: str, turns: list[Turn], model_type: type[T], use_cache: bool = True,
                 check: Callable[[T], None] | None = None, max_wait: float = 10.0,
                 max_attempts: int | None = None) -> GeminiResult[T]:
        """يرسل الطلب ويعيد ردًا متحققًا منه.

        `check` تحقق إضافي يرفع InvalidModelResponse عند التناقض. ‏`max_wait` أقصى انتظار لكل محاولة بالثواني.
        """
        schema = gemini_schema(model_type)
        key = self.cache_key(task, system, turns, schema)
        if use_cache and (body := self.cache.get(key)) is not None:
            try:
                return GeminiResult(self._validate(body, model_type, check), self.config.model, cached=True)
            except InvalidModelResponse:
                self.cache.delete(key)
        if not self.config.has_key:
            raise MissingApiKey()

        last: GeminiError | None = None
        attempts = self.config.max_retries + 1
        if max_attempts is not None:
            attempts = max(1, min(attempts, max_attempts))
        for attempt in range(attempts):
            try:
                if not self.limiter.acquire(max_wait):
                    raise RateLimited("local minute limit")
                if not self.cache.reserve_request(self.config.daily_request_limit):
                    raise LocalDailyLimit()
                started = time.monotonic()
                raw = self.transport.send(self.config, system, turns, schema)
                latency = int((time.monotonic() - started) * 1000)
                self.cache.add_tokens(raw.prompt_tokens, raw.output_tokens)
                self._raise_if_unusable(raw)
                data = self._validate(raw.text, model_type, check)
                if use_cache:
                    self.cache.put(key, task, self.config.model, data.model_dump_json(), raw.prompt_tokens, raw.output_tokens)
                return GeminiResult(data, self.config.model, False, latency, raw.prompt_tokens, raw.output_tokens)
            except GeminiError as exc:
                last = exc
                log.warning("gemini %s attempt %d failed: %s %s", task, attempt + 1, exc.code,
                            redact(exc.detail, self.config.api_key)[:200])
                if not exc.retryable or attempt == attempts - 1:
                    break
                wait = exc.retry_after if exc.retry_after is not None else min(2 ** attempt, 20) + random.uniform(0, 0.5)
                if wait > max_wait:
                    break
                self.sleep(wait)
        assert last is not None
        raise last

    @staticmethod
    def _raise_if_unusable(raw: RawResponse) -> None:
        if raw.block_reason and "UNSPECIFIED" not in raw.block_reason:
            raise ContentBlocked(raw.block_reason)
        if raw.finish_reason in _BLOCKING:
            raise ContentBlocked(raw.finish_reason)
        if raw.finish_reason == "MAX_TOKENS":
            raise InvalidModelResponse("response was cut at max_output_tokens")
        if not raw.text.strip():
            raise InvalidModelResponse("empty response")

    @staticmethod
    def _validate(body: str, model_type: type[T], check: Callable[[T], None] | None) -> T:
        try:
            data = model_type.model_validate_json(body)
        except ValidationError as exc:
            fields = ", ".join(sorted({".".join(map(str, e["loc"])) or "json" for e in exc.errors()})[:6])
            raise InvalidModelResponse(f"schema mismatch: {fields}") from None
        if check:
            check(data)
        return data
