"""Gemini provider: request shape, response handling and error mapping, with a fake client (no network)."""
import pytest

pytest.importorskip("google.genai")
from google.genai import errors, types  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.services.llm import providers  # noqa: E402
from app.services.llm.providers import GeminiProvider, LLMError, RuleBasedProvider, _strip_keys  # noqa: E402

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["alternatives"],
          "properties": {"alternatives": {"type": "array", "items": {
              "type": "object", "additionalProperties": False, "properties": {"text": {"type": "string"}}}}}}


def _response(text=None, finish="STOP", block=None):
    cand = types.Candidate(content=types.Content(role="model", parts=[types.Part(text=text)] if text else []),
                           finish_reason=finish)
    feedback = types.GenerateContentResponsePromptFeedback(block_reason=block) if block else None
    return types.GenerateContentResponse(candidates=[cand], prompt_feedback=feedback)


class FakeModels:
    def __init__(self, result):
        self.result, self.calls = result, []

    def generate_content(self, **kw):
        self.calls.append(kw)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def _provider(result, thinking="low"):
    p = GeminiProvider("test-key", "gemini-3.8-flash", thinking, timeout=5)
    p.client = type("C", (), {"models": FakeModels(result)})()
    return p


def test_strip_keys_removes_additional_properties_everywhere():
    out = _strip_keys(SCHEMA)
    assert "additionalProperties" not in out
    assert "additionalProperties" not in out["properties"]["alternatives"]["items"]
    assert out["required"] == ["alternatives"]


def test_request_uses_json_schema_system_prompt_and_thinking_level():
    p = _provider(_response('{"alternatives": [{"text": "Built X"}]}'))
    assert p.generate_json("SYS", "PROMPT", SCHEMA, max_tokens=900) == {"alternatives": [{"text": "Built X"}]}
    call = p.client.models.calls[0]
    cfg = call["config"]
    assert call["model"] == "gemini-3.8-flash" and call["contents"] == "PROMPT"
    assert cfg.system_instruction == "SYS" and cfg.max_output_tokens == 900
    assert cfg.response_mime_type == "application/json"
    assert "additionalProperties" not in cfg.response_json_schema
    assert cfg.thinking_config.thinking_level == types.ThinkingLevel.LOW


def test_empty_thinking_level_uses_model_default():
    p = _provider(_response("{}"), thinking="")
    p.generate_json("s", "p", SCHEMA)
    assert p.client.models.calls[0]["config"].thinking_config is None


@pytest.mark.parametrize("resp, message", [
    (_response('{"a": 1', finish="MAX_TOKENS"), "cut off"),
    (_response(None, finish="SAFETY"), "declined"),
    (_response(None, block="SAFETY"), "declined"),
    (_response(None), "no text"),
    (_response("not json"), "malformed JSON"),
])
def test_bad_responses_raise_llm_error(resp, message):
    with pytest.raises(LLMError, match=message):
        _provider(resp).generate_json("s", "p", SCHEMA)


@pytest.mark.parametrize("exc, message", [
    (errors.ClientError(429, {"error": {"code": 429, "message": "quota", "status": "RESOURCE_EXHAUSTED"}}), "rate-limiting"),
    (errors.ClientError(400, {"error": {"code": 400, "message": "API key not valid", "status": "INVALID_ARGUMENT",
                                        "details": [{"reason": "API_KEY_INVALID"}]}}), "credentials"),
    (errors.ClientError(404, {"error": {"code": 404, "message": "not found", "status": "NOT_FOUND"}}), "GEMINI_MODEL"),
    (errors.ServerError(503, {"error": {"code": 503, "message": "overloaded", "status": "UNAVAILABLE"}}), "busy"),
    (ConnectionError("down"), "Could not reach"),
])
def test_api_errors_map_to_friendly_llm_errors(exc, message):
    with pytest.raises(LLMError, match=message):
        _provider(exc).generate_json("s", "p", SCHEMA)


class PerModel:
    """Fake client whose answer depends on the model asked."""
    def __init__(self, by_model):
        self.by_model, self.calls = by_model, []

    def generate_content(self, **kw):
        self.calls.append(kw)
        r = self.by_model[kw["model"]]
        if isinstance(r, Exception):
            raise r
        return r


BUSY = errors.ServerError(503, {"error": {"code": 503, "message": "overloaded", "status": "UNAVAILABLE"}})
GONE = errors.ClientError(404, {"error": {"code": 404, "message": "not found", "status": "NOT_FOUND"}})


def test_overloaded_model_falls_back_to_the_next_one():
    p = GeminiProvider("k", "gemini-3.8-flash", "low", timeout=5, fallbacks=["gemini-3.7-flash", "gemini-2.5-flash"])
    p.client = type("C", (), {"models": PerModel({"gemini-3.8-flash": BUSY, "gemini-3.7-flash": GONE,
                                                   "gemini-2.5-flash": _response('{"alternatives": []}')})})()
    assert p.generate_json("s", "p", SCHEMA) == {"alternatives": []}
    calls = p.client.models.calls
    assert [c["model"] for c in calls] == ["gemini-3.8-flash", "gemini-3.7-flash", "gemini-2.5-flash"]
    assert calls[-1]["config"].thinking_config is None  # 2.x models don't take thinking_level


def test_all_models_busy_raises_friendly_error():
    p = GeminiProvider("k", "gemini-3.8-flash", "low", timeout=5, fallbacks=["gemini-3.7-flash"])
    p.client = type("C", (), {"models": PerModel({"gemini-3.8-flash": BUSY, "gemini-3.7-flash": BUSY})})()
    with pytest.raises(LLMError, match="busy"):
        p.generate_json("s", "p", SCHEMA)


def test_get_provider_selects_gemini_only_with_a_key(monkeypatch):
    for var in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", None)
    providers.get_provider.cache_clear()
    try:
        p = providers.get_provider()
        assert isinstance(p, RuleBasedProvider) and "GEMINI_API_KEY" in p.reason
        monkeypatch.setattr(settings, "gemini_api_key", "test-key")
        providers.get_provider.cache_clear()
        p = providers.get_provider()
        assert isinstance(p, GeminiProvider) and p.info() == {"provider": "gemini", "model": settings.gemini_model,
                                                              "generative": True}
    finally:
        providers.get_provider.cache_clear()
