"""OpenRouter adapter (LLM_PROVIDER=openrouter). Decision D-047; design in doc/architecture/12 section 10.2a.

OpenAI-compatible chat completions. Settings used (service .env):
  LLM_BASE_URL          https://openrouter.ai/api/v1
  OpenRouter_APIkey     the OpenRouter API key (the variable name is fixed; see decision D-051)
  LLM_MODEL             an OpenRouter model slug, <vendor>/<model>; never hard-coded here
  OPENROUTER_SITE_URL   optional, sent as HTTP-Referer
  OPENROUTER_APP_TITLE  optional, sent as X-Title
HTTP_TRANSPORT is None in production. Tests replace it with an httpx.MockTransport.
No response_format is sent: JSON support differs by model, so the prompt asks for JSON and the schema check guards it.
"""
from __future__ import annotations

import httpx

from platform_svc.llm.core import ProviderError

HTTP_TRANSPORT = None
CHAT_PATH = "/chat/completions"


class OpenRouterProvider:
    name = "openrouter"

    def model_for(self, settings) -> str:
        return settings.llm_model or "not-set"

    def complete(self, settings, system: str, user_text: str) -> tuple[str, dict]:
        missing = [name for name, value in (("LLM_BASE_URL", settings.llm_base_url),
                                             ("OpenRouter_APIkey", settings.openrouter_api_key),
                                             ("LLM_MODEL", settings.llm_model)) if not value]
        if missing:
            raise ProviderError("LLM_NOT_CONFIGURED", "missing " + ", ".join(missing), False)
        url = settings.llm_base_url.rstrip("/") + CHAT_PATH
        headers = {"Authorization": f"Bearer {settings.openrouter_api_key}", "Content-Type": "application/json"}
        if settings.openrouter_site_url:
            headers["HTTP-Referer"] = settings.openrouter_site_url
        if settings.openrouter_app_title:
            headers["X-Title"] = settings.openrouter_app_title
        body = {
            "model": settings.llm_model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user_text}],
            "temperature": 0,
            "max_tokens": settings.llm_max_output_tokens,
        }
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
            # 401 bad key, 402 no credit, 403 no access, 404 unknown model slug: not retried.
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
