"""
Configurable LLM provider architecture.

LLM_PROVIDER = anthropic (default) | gemini | openai | rule_based

* AnthropicProvider: official `anthropic` SDK, Claude Opus 5.5, JSON-schema
  structured outputs, explicit effort, and server-side refusal fallback
  (`fallbacks: "default"`, beta server-side-fallback-2026-07-01).
* GeminiProvider: official `google-genai` SDK (default gemini-3.8-flash),
  JSON-schema structured output, configurable thinking level.
* OpenAIProvider: optional, official `openai` SDK (only if installed + keyed).
* RuleBasedProvider: deterministic, no network. Used when no LLM credentials
  are configured. Its outputs are labelled `provider: rule_based` in the API.

The app never depends on an LLM for its core analysis: parsing, skill
extraction, similarity, classification and ATS scoring are local ML/NLP.
"""
from __future__ import annotations

import json
import logging
import os
from abc import ABC, abstractmethod
from functools import lru_cache

from app.core.config import settings

log = logging.getLogger("app.llm")


class LLMError(Exception):
    """Provider failed (network, quota, refusal). Callers fall back to the rule-based path."""


class LLMProvider(ABC):
    name = "base"
    model = ""

    @property
    def is_generative(self) -> bool:
        return True

    @abstractmethod
    def generate_json(self, system: str, prompt: str, schema: dict, max_tokens: int = 16000) -> dict:
        ...

    def info(self) -> dict:
        return {"provider": self.name, "model": self.model, "generative": self.is_generative}


class AnthropicProvider(LLMProvider):
    name = "anthropic"

    def __init__(self, api_key: str | None, model: str, effort: str, timeout: float):
        import anthropic
        self._anthropic = anthropic
        # api_key=None lets the SDK resolve ANTHROPIC_API_KEY / ANTHROPIC_AUTH_TOKEN / an `ant auth` profile
        self.client = anthropic.Anthropic(api_key=api_key, timeout=timeout, max_retries=2) if api_key \
            else anthropic.Anthropic(timeout=timeout, max_retries=2)
        self.model = model
        self.effort = effort

    def generate_json(self, system: str, prompt: str, schema: dict, max_tokens: int = 16000) -> dict:
        a = self._anthropic
        try:
            resp = self.client.beta.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": prompt}],
                output_config={"effort": self.effort, "format": {"type": "json_schema", "schema": schema}},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except a.RateLimitError as exc:
            raise LLMError("The AI provider is rate-limiting requests; try again shortly.") from exc
        except a.AuthenticationError as exc:
            raise LLMError("The AI provider rejected the configured credentials.") from exc
        except a.BadRequestError as exc:
            raise LLMError(f"The AI provider rejected the request: {exc.message}") from exc
        except a.APIStatusError as exc:
            raise LLMError(f"AI provider error ({exc.status_code}).") from exc
        except a.APIConnectionError as exc:
            raise LLMError("Could not reach the AI provider.") from exc
        if resp.stop_reason == "refusal":
            raise LLMError("The AI provider declined this request.")
        if resp.stop_reason == "max_tokens":
            raise LLMError("The AI response was cut off before completion.")
        text = next((b.text for b in resp.content if b.type == "text"), None)
        if not text:
            raise LLMError("The AI provider returned no text.")
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise LLMError("The AI provider returned malformed JSON.") from exc


class OpenAIProvider(LLMProvider):
    name = "openai"

    def __init__(self, api_key: str, model: str, timeout: float):
        from openai import OpenAI
        self.client = OpenAI(api_key=api_key, timeout=timeout)
        self.model = model

    def generate_json(self, system: str, prompt: str, schema: dict, max_tokens: int = 4000) -> dict:
        try:
            resp = self.client.chat.completions.create(
                model=self.model, max_tokens=max_tokens,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                response_format={"type": "json_schema", "json_schema": {"name": "result", "schema": schema, "strict": True}},
            )
            return json.loads(resp.choices[0].message.content)
        except Exception as exc:  # noqa: BLE001 - provider-agnostic wrapper
            raise LLMError(f"OpenAI provider failed: {exc.__class__.__name__}") from exc


def _strip_keys(schema, keys=("additionalProperties",)):
    """Gemini accepts a subset of JSON Schema; drop strictness-only keywords it may reject."""
    if isinstance(schema, dict):
        return {k: _strip_keys(v, keys) for k, v in schema.items() if k not in keys}
    if isinstance(schema, list):
        return [_strip_keys(v, keys) for v in schema]
    return schema


class GeminiProvider(LLMProvider):
    """Google Gemini via the official `google-genai` SDK, with JSON-schema structured output."""
    name = "gemini"

    def __init__(self, api_key: str | None, model: str, thinking_level: str | None, timeout: float):
        from google import genai
        from google.genai import errors, types
        self._types, self._errors = types, errors
        http = types.HttpOptions(timeout=int(timeout * 1000),
                                 retry_options=types.HttpRetryOptions(attempts=3, http_status_codes=[429, 500, 502, 503, 504]))
        # api_key=None lets the SDK resolve GEMINI_API_KEY / GOOGLE_API_KEY from the environment
        self.client = genai.Client(api_key=api_key, http_options=http) if api_key else genai.Client(http_options=http)
        self.model = model
        self.thinking_level = (thinking_level or "").upper() or None

    def generate_json(self, system: str, prompt: str, schema: dict, max_tokens: int = 16000) -> dict:
        t, e = self._types, self._errors
        config = t.GenerateContentConfig(
            system_instruction=system,
            max_output_tokens=max_tokens,
            response_mime_type="application/json",
            response_json_schema=_strip_keys(schema),
            thinking_config=t.ThinkingConfig(thinking_level=self.thinking_level) if self.thinking_level else None,
            automatic_function_calling=t.AutomaticFunctionCallingConfig(disable=True),  # no tools are used
        )
        try:
            resp = self.client.models.generate_content(model=self.model, contents=prompt, config=config)
        except e.ClientError as exc:
            if exc.code == 429:
                raise LLMError("The AI provider is rate-limiting requests; try again shortly.") from exc
            if exc.code in (401, 403) or "API_KEY" in str(exc):
                raise LLMError("The AI provider rejected the configured credentials.") from exc
            if exc.code == 404:
                raise LLMError(f"Gemini model '{self.model}' was not found; check GEMINI_MODEL.") from exc
            raise LLMError(f"The AI provider rejected the request: {exc.message}") from exc
        except e.APIError as exc:
            raise LLMError(f"AI provider error ({exc.code}).") from exc
        except Exception as exc:  # noqa: BLE001 - network/timeouts surface as httpx errors
            raise LLMError("Could not reach the AI provider.") from exc

        feedback = getattr(resp, "prompt_feedback", None)
        if feedback is not None and getattr(feedback, "block_reason", None):
            raise LLMError("The AI provider declined this request.")
        cand = (resp.candidates or [None])[0]
        reason = getattr(getattr(cand, "finish_reason", None), "value", None)
        if reason == "MAX_TOKENS":
            raise LLMError("The AI response was cut off before completion.")
        if reason and reason not in ("STOP", "FINISH_REASON_UNSPECIFIED"):
            raise LLMError("The AI provider declined this request.")
        text = resp.text
        if not text:
            raise LLMError("The AI provider returned no text.")
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise LLMError("The AI provider returned malformed JSON.") from exc


class RuleBasedProvider(LLMProvider):
    """Marker provider: services switch to their deterministic implementations."""
    name = "rule_based"
    model = "deterministic-rules-v1"

    def __init__(self, reason: str = ""):
        self.reason = reason

    @property
    def is_generative(self) -> bool:
        return False

    def generate_json(self, system: str, prompt: str, schema: dict, max_tokens: int = 0) -> dict:
        raise LLMError("Rule-based provider does not generate text")

    def info(self) -> dict:
        return {**super().info(), "reason": self.reason}


def _anthropic_credentials_present() -> bool:
    return bool(settings.anthropic_api_key or os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"))


@lru_cache(maxsize=1)
def get_provider() -> LLMProvider:
    choice = settings.llm_provider.lower()
    try:
        if choice == "anthropic":
            if _anthropic_credentials_present():
                return AnthropicProvider(settings.anthropic_api_key, settings.anthropic_model, settings.anthropic_effort,
                                         settings.llm_timeout_seconds)
            return RuleBasedProvider("LLM_PROVIDER=anthropic but no ANTHROPIC_API_KEY is configured")
        if choice == "gemini":
            if settings.gemini_api_key or os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"):
                return GeminiProvider(settings.gemini_api_key, settings.gemini_model, settings.gemini_thinking_level,
                                      settings.llm_timeout_seconds)
            return RuleBasedProvider("LLM_PROVIDER=gemini but no GEMINI_API_KEY is configured")
        if choice == "openai":
            if settings.openai_api_key:
                return OpenAIProvider(settings.openai_api_key, settings.openai_model, settings.llm_timeout_seconds)
            return RuleBasedProvider("LLM_PROVIDER=openai but no OPENAI_API_KEY is configured")
    except ImportError as exc:
        log.warning("LLM SDK not installed: %s", exc)
        return RuleBasedProvider(f"SDK for '{choice}' is not installed")
    return RuleBasedProvider("LLM_PROVIDER=rule_based")
