"""Dentsu GPT-compatible gateway (LLM_PROVIDER=dentsu_gpt).

URL: {LLM_BASE_URL}/openai/deployments/{LLM_MODEL}/chat/completions?api-version={LLM_API_VERSION}
Auth header: Ocp-Apim-Subscription-Key = LLM_API_KEY. Answer: choices[0].message.content.
HTTP_TRANSPORT is None in production. Tests replace it with an httpx.MockTransport.
"""
from __future__ import annotations

import httpx

from platform_svc.llm.core import ProviderError

HTTP_TRANSPORT = None


class DentsuGPTProvider:
    name = "dentsu_gpt"

    def model_for(self, settings) -> str:
        return settings.llm_model or "not-set"

    def complete(self, settings, system: str, user_text: str) -> tuple[str, dict]:
        missing = [name for name, value in (("LLM_BASE_URL", settings.llm_base_url),
                                             ("LLM_API_KEY", settings.llm_api_key),
                                             ("LLM_MODEL", settings.llm_model),
                                             ("LLM_API_VERSION", settings.llm_api_version)) if not value]
        if missing:
            raise ProviderError("LLM_NOT_CONFIGURED", "missing " + ", ".join(missing), False)
        url = (f"{settings.llm_base_url.rstrip('/')}/openai/deployments/{settings.llm_model}"
               f"/chat/completions?api-version={settings.llm_api_version}")
        headers = {"Ocp-Apim-Subscription-Key": settings.llm_api_key, "Content-Type": "application/json"}
        for header, value in (("x-service-line", settings.llm_service_line), ("x-brand", settings.llm_brand),
                              ("x-project", settings.llm_project)):
            if value:
                headers[header] = value
        body = {"messages": [{"role": "system", "content": system}, {"role": "user", "content": user_text}],
                "temperature": 0, "max_tokens": settings.llm_max_output_tokens}
        try:
            with httpx.Client(timeout=settings.llm_timeout_seconds, transport=HTTP_TRANSPORT) as client:
                response = client.post(url, headers=headers, json=body)
        except httpx.TimeoutException:
            raise ProviderError("LLM_TIMEOUT", "gateway call timed out", True) from None
        except httpx.HTTPError:
            raise ProviderError("LLM_PROVIDER_ERROR", "gateway connection failed", True) from None
        if response.status_code == 429 or response.status_code >= 500:
            raise ProviderError("LLM_PROVIDER_ERROR", f"gateway returned HTTP {response.status_code}", True)
        if response.status_code >= 400:
            raise ProviderError("LLM_PROVIDER_ERROR", f"gateway returned HTTP {response.status_code}", False)
        data = response.json()
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise ProviderError("LLM_PROVIDER_ERROR", "gateway answer has no choices", False) from None
        if isinstance(content, list):
            content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
        usage = data.get("usage", {})
        return content, {"input_tokens": usage.get("prompt_tokens"), "output_tokens": usage.get("completion_tokens")}
