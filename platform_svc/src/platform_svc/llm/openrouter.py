"""OpenRouter adapter (LLM_PROVIDER=openrouter). Decision D-047; configuration decision D-058; doc/architecture/12 section 10.2a.

Every LLM call of the strategy and optimization containers goes through this adapter when LLM_PROVIDER=openrouter.
It uses the OpenAI-compatible chat completions request. Settings used (service .env):
  OPENROUTER_API_TYPE    openai (the only type supported)
  OPENROUTER_ENDPOINT    https://openrouter.ai/api/v1
  OPENROUTER_MODEL       any OpenRouter model id, for example openai/gpt-4o-mini (falls back to LLM_MODEL)
  OPENROUTER_API_KEY     the OpenRouter key (falls back to the older name OpenRouter_APIkey)
  OPENROUTER_JSON_MODE   true sends response_format json_object (the default)
  OPENROUTER_SITE_URL    optional attribution header HTTP-Referer
  OPENROUTER_APP_TITLE   optional attribution header X-Title
HTTP_TRANSPORT is None in production. Tests replace it with an httpx.MockTransport.
"""
from __future__ import annotations

import httpx

from platform_svc.llm.core import ProviderError

HTTP_TRANSPORT = None
CHAT_PATH = "/chat/completions"


class OpenRouterProvider:
    name = "openrouter"

    def model_for(self, settings) -> str:
        return self._model(settings) or "not-set"

    @staticmethod
    def _model(settings) -> str | None:
        return getattr(settings, "openrouter_model", None) or settings.llm_model

    @staticmethod
    def _endpoint(settings) -> str | None:
        return getattr(settings, "openrouter_endpoint", None) or settings.llm_base_url

    def complete(self, settings, system: str, user_text: str) -> tuple[str, dict]:
        api_type = (getattr(settings, "openrouter_api_type", None) or "openai").strip().lower()
        if api_type != "openai":
            raise ProviderError("LLM_NOT_CONFIGURED", "OPENROUTER_API_TYPE must be openai", False)
        model = self._model(settings)
        endpoint = self._endpoint(settings)
        missing = [name for name, value in (("OPENROUTER_API_KEY", settings.openrouter_api_key),
                                             ("OPENROUTER_MODEL", model), ("OPENROUTER_ENDPOINT", endpoint))
                   if not value]
        if missing:
            raise ProviderError("LLM_NOT_CONFIGURED", "missing " + ", ".join(missing), False)
        url = endpoint.rstrip("/") + CHAT_PATH
        headers = {"Authorization": f"Bearer {settings.openrouter_api_key}", "Content-Type": "application/json"}
        if settings.openrouter_site_url:
            headers["HTTP-Referer"] = settings.openrouter_site_url
        if settings.openrouter_app_title:
            headers["X-Title"] = settings.openrouter_app_title
        body = {
            "model": model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user_text}],
            "temperature": 0,
            "max_tokens": settings.llm_max_output_tokens,
        }
        if getattr(settings, "openrouter_json_mode", True):
            body["response_format"] = {"type": "json_object"}
        try:
            with httpx.Client(timeout=settings.llm_timeout_seconds, transport=HTTP_TRANSPORT) as client:
                response = client.post(url, headers=headers, json=body)
        except httpx.TimeoutException:
            raise ProviderError("LLM_TIMEOUT", "OpenRouter call timed out", True) from None
        except httpx.HTTPError:
            raise ProviderError("LLM_PROVIDER_ERROR", "OpenRouter connection failed", True) from None
        status = response.status_code
        if status == 429 or status >= 500:
            raise ProviderError("LLM_PROVIDER_ERROR", f"OpenRouter returned HTTP {status}", True)
        if status >= 400:
            # 401 bad key, 402 no credit, 403 no access, 404 unknown model id: not retried.
            raise ProviderError("LLM_PROVIDER_ERROR", f"OpenRouter returned HTTP {status}", False)
        try:
            data = response.json()
        except ValueError:
            raise ProviderError("LLM_PROVIDER_ERROR", "OpenRouter answer is not JSON", False) from None
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            # An error object in the body, or an answer without choices, lands here.
            raise ProviderError("LLM_PROVIDER_ERROR", "OpenRouter answer has no choices", False) from None
        if isinstance(content, list):
            content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
        usage = data.get("usage") or {}
        return content, {
            "input_tokens": usage.get("prompt_tokens"),
            "output_tokens": usage.get("completion_tokens"),
            # The slug that actually answered; core.call_llm records it in llm_calls.model.
            "served_model": data.get("model"),
        }