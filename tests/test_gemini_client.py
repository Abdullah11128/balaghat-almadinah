"""عميل Gemini: الأخطاء، إعادة المحاولة، الذاكرة المؤقتة، الحدود، وحماية المفتاح. بلا أي طلب حقيقي."""
import logging
import sys
import types as pytypes

import pytest

from balaghat.ai.cache import MinuteLimiter
from balaghat.ai.client import GenAITransport, RawResponse, Turn, map_api_error, redact
from balaghat.ai.errors import (BadRequest, ContentBlocked, GeminiError, InvalidApiKey, InvalidModelResponse, LocalDailyLimit, MissingApiKey,
                                ModelNotFound, NetworkError, QuotaExhausted, RateLimited, RequestTimeout, ServerError)
from balaghat.ai.schemas import ComplaintAnalysis, ConnectionCheck, gemini_schema
from balaghat.settings import GeminiConfig

from conftest import FAKE_KEY, analysis_json

OK = {"ok": True, "message": "أهلًا"}


def call(client, text="مرحبا", **kw):
    return client.generate(task="t", system="s", turns=[Turn("user", text)], model_type=ConnectionCheck, **kw)


class ApiError(Exception):
    def __init__(self, code, message="", status=""):
        super().__init__(f"{code} {status} {message}")
        self.code, self.message, self.status = code, message, status


def test_missing_key_raises_before_any_request(make_client):
    client, t = make_client(OK, api_key="")
    with pytest.raises(MissingApiKey):
        call(client)
    assert t.calls == []


def test_valid_response_is_cached_and_not_requested_twice(make_client):
    client, t = make_client(OK)
    assert call(client).cached is False
    assert call(client).cached is True
    assert len(t.calls) == 1
    call(client, "نص مختلف")
    client.set_model("gemini-other")
    call(client)
    assert len(t.calls) == 3          # نص آخر أو نموذج آخر = طلب جديد


def test_invalid_json_is_retried_then_reported_and_never_cached(make_client):
    client, t = make_client("not json", max_retries=2)
    with pytest.raises(InvalidModelResponse):
        call(client)
    assert len(t.calls) == 3
    assert client.cache.usage_today()["cached_responses"] == 0
    client2, t2 = make_client('{"ok": true}', OK)
    assert call(client2, "نص").data.ok and len(t2.calls) == 2


def test_transient_errors_are_retried_with_backoff(make_client):
    client, t = make_client(ServerError("503"), RequestTimeout("slow"), OK)
    assert call(client, max_wait=30).data.ok
    assert len(t.calls) == 3 and len(client.sleeps) == 2 and client.sleeps[1] > client.sleeps[0]


def test_retry_after_from_server_is_respected(make_client):
    client, t = make_client(RateLimited("429", retry_after=7), OK)
    call(client, max_wait=30)
    assert client.sleeps == [7]
    client, t = make_client(RateLimited("429", retry_after=50), OK)
    with pytest.raises(RateLimited):
        call(client, "آخر", max_wait=10)      # الواجهة لا تنتظر 50 ثانية
    assert len(t.calls) == 1


@pytest.mark.parametrize("error", [InvalidApiKey("x"), ModelNotFound("x"), QuotaExhausted("x"), BadRequest("x"), ContentBlocked("x")])
def test_permanent_errors_are_not_retried(make_client, error):
    client, t = make_client(error, OK)
    with pytest.raises(type(error)):
        call(client)
    assert len(t.calls) == 1


@pytest.mark.parametrize("raw, expected", [
    (RawResponse("", finish_reason="SAFETY"), ContentBlocked), (RawResponse("", "", block_reason="PROHIBITED_CONTENT"), ContentBlocked),
    (RawResponse('{"ok": tr', finish_reason="MAX_TOKENS"), InvalidModelResponse), (RawResponse("  "), InvalidModelResponse)])
def test_unusable_responses(make_client, raw, expected):
    client, _ = make_client(raw, max_retries=0)
    with pytest.raises(expected):
        call(client)


def test_daily_limit_stops_requests(make_client):
    client, t = make_client(OK, daily_request_limit=2)
    call(client, "1"), call(client, "2")
    with pytest.raises(LocalDailyLimit):
        call(client, "3")
    assert len(t.calls) == 2
    assert call(client, "1").cached        # المحفوظ يبقى متاحًا


def test_minute_limiter_waits_or_refuses():
    now, slept = [0.0], []

    def sleep(s):
        slept.append(s)
        now[0] += s

    lim = MinuteLimiter(2, clock=lambda: now[0], sleep=sleep)
    assert lim.acquire(0) and lim.acquire(0)
    assert not lim.acquire(5) and slept == []
    assert lim.acquire(61) and 59 < slept[0] < 61


@pytest.mark.parametrize("exc, expected", [
    (ApiError(400, "API key not valid. Please pass a valid API key."), InvalidApiKey), (ApiError(403, "denied"), InvalidApiKey),
    (ApiError(404, "models/x is not found"), ModelNotFound), (ApiError(429, "Please retry in 12.5s."), RateLimited),
    (ApiError(429, "quota metric GenerateRequestsPerDayPerProjectPerModel-FreeTier"), QuotaExhausted), (ApiError(503, "overloaded"), ServerError),
    (ApiError(504, "deadline"), RequestTimeout), (ApiError(400, "thinking level is not supported"), BadRequest),
    (type("ReadTimeout", (Exception,), {})("x"), RequestTimeout), (type("ConnectError", (Exception,), {})("x"), NetworkError),
    (RuntimeError("?"), GeminiError)])
def test_error_mapping(exc, expected):
    err = map_api_error(exc)
    assert type(err) is expected and err.message_ar()
    if "12.5" in str(exc):
        assert err.retry_after == 12.5


def test_key_never_appears_in_errors_logs_or_repr(make_client, caplog):
    leak = map_api_error(ApiError(500, f"url?key={FAKE_KEY}"), FAKE_KEY)
    assert FAKE_KEY not in str(leak) + leak.detail + leak.message_ar()
    assert FAKE_KEY not in redact(f"x {FAKE_KEY} y")
    client, _ = make_client(ServerError(f"bad {FAKE_KEY}"), max_retries=0)
    with caplog.at_level(logging.DEBUG), pytest.raises(ServerError):
        call(client)
    assert caplog.text and FAKE_KEY not in caplog.text
    assert FAKE_KEY not in repr(client.config)


def test_placeholder_key_counts_as_missing(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "your_api_key")
    assert not GeminiConfig.from_env().has_key
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_KEY)
    monkeypatch.setenv("GEMINI_MODEL", "gemini-custom")
    cfg = GeminiConfig.from_env()
    assert cfg.has_key and cfg.model == "gemini-custom"


def test_transport_calls_sdk_with_documented_arguments(monkeypatch, photo_bytes):
    """يتحقق من شكل الاستدعاء: نموذج، أدوار، صورة، مخطط JSON، ومهلة بالملّي ثانية."""
    from balaghat.ai.images import prepare_image
    seen = {}

    class Part:
        from_text = staticmethod(lambda *, text: ("text", text))
        from_bytes = staticmethod(lambda *, data, mime_type: ("image", mime_type, len(data)))

    class Models:
        def generate_content(self, *, model, contents, config):
            seen.update(model=model, contents=contents, config=config)
            return pytypes.SimpleNamespace(text='{"ok": true, "message": "x"}', candidates=[pytypes.SimpleNamespace(finish_reason=pytypes.SimpleNamespace(name="STOP"))],
                                           prompt_feedback=None, usage_metadata=pytypes.SimpleNamespace(prompt_token_count=9, candidates_token_count=4, thoughts_token_count=2))

    genai = pytypes.ModuleType("google.genai")
    genai.types = pytypes.SimpleNamespace(Part=Part, Content=lambda role, parts: (role, parts), HttpOptions=lambda timeout: {"timeout": timeout},
                                          GenerateContentConfig=lambda **k: k)
    genai.Client = lambda api_key, http_options: (seen.update(key=api_key, http=http_options), pytypes.SimpleNamespace(models=Models()))[1]
    google = pytypes.ModuleType("google")
    google.genai = genai
    monkeypatch.setitem(sys.modules, "google", google)
    monkeypatch.setitem(sys.modules, "google.genai", genai)
    img = prepare_image(photo_bytes())
    raw = GenAITransport().send(GeminiConfig(api_key=FAKE_KEY, model="m", timeout_s=40), "sys", [Turn("user", "نص", (img,))], gemini_schema(ConnectionCheck))
    assert raw == RawResponse('{"ok": true, "message": "x"}', "STOP", "", 9, 6)
    assert seen["model"] == "m" and seen["http"] == {"timeout": 40_000}
    assert seen["contents"] == [("user", [("image", "image/jpeg", len(img.data)), ("text", "نص")])]
    cfg = seen["config"]
    assert cfg["response_mime_type"] == "application/json" and cfg["response_json_schema"]["type"] == "object"
    assert cfg["thinking_config"] == {"thinking_level": "low"} and "temperature" not in cfg


def test_installed_sdk_accepts_our_request():
    """يعمل فقط إذا كانت google-genai مثبتة: يبني الطلب بأنواع المكتبة الحقيقية دون إرساله."""
    pytest.importorskip("google.genai")
    from google.genai import types
    cfg = GenAITransport.build_config(GeminiConfig(), "sys", gemini_schema(ComplaintAnalysis))
    built = types.GenerateContentConfig(**cfg)
    assert built.response_mime_type == "application/json"
    types.HttpOptions(timeout=40_000)
    types.Content(role="user", parts=[types.Part.from_bytes(data=b"x", mime_type="image/jpeg"), types.Part.from_text(text="x")])


def test_schema_is_flat_and_ordered():
    s = gemini_schema(ComplaintAnalysis)
    text = str(s)
    assert "$ref" not in text and "minLength" not in text and "default" not in s
    order = list(s["properties"])
    assert order.index("text_evidence") < order.index("department") and order.index("urgency_reason") < order.index("urgency")
    assert set(s["required"]) == set(order)
    ComplaintAnalysis.model_validate(analysis_json())
