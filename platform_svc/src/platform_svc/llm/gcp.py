"""Google Cloud Vertex AI adapter, Gemini generateContent (LLM_PROVIDER=gcp_vertex).

Settings used (service .env): GCP_PROJECT_ID, GCP_LOCATION (default us-central1), LLM_MODEL (for example a
gemini model id), and one of GCP_SERVICE_ACCOUNT_FILE (path to a service-account JSON key) or LLM_API_KEY (an OAuth
access token). HTTP_TRANSPORT and TOKEN_SOURCE are None in production; tests replace them.
"""
from __future__ import annotations

import httpx

from platform_svc.llm.core import ProviderError

HTTP_TRANSPORT = None
TOKEN_SOURCE = None
SCOPE = "https://www.googleapis.com/auth/cloud-platform"
_CREDENTIALS: dict = {}


def _bearer(settings) -> str:
    if TOKEN_SOURCE is not None:
        return TOKEN_SOURCE(settings)
    if settings.gcp_service_account_file:
        from google.auth.transport.requests import Request
        from google.oauth2 import service_account
        path = settings.gcp_service_account_file
        creds = _CREDENTIALS.get(path)
        if creds is None:
            creds = service_account.Credentials.from_service_account_file(path, scopes=[SCOPE])
            _CREDENTIALS[path] = creds
        if not creds.valid:
            creds.refresh(Request())
        return creds.token
    if settings.llm_api_key:
        return settings.llm_api_key
    raise ProviderError("LLM_NOT_CONFIGURED", "set GCP_SERVICE_ACCOUNT_FILE or LLM_API_KEY (access token)", False)


class GCPVertexProvider:
    name = "gcp_vertex"

    def model_for(self, settings) -> str:
        return settings.llm_model or "not-set"

    def complete(self, settings, system: str, user_text: str) -> tuple[str, dict]:
        if not settings.gcp_project_id or not settings.llm_model:
            raise ProviderError("LLM_NOT_CONFIGURED", "GCP_PROJECT_ID and LLM_MODEL are required", False)
        location = settings.gcp_location or "us-central1"
        url = (f"https://{location}-aiplatform.googleapis.com/v1/projects/{settings.gcp_project_id}"
               f"/locations/{location}/publishers/google/models/{settings.llm_model}:generateContent")
        try:
            token = _bearer(settings)
        except ProviderError:
            raise
        except Exception:
            raise ProviderError("LLM_NOT_CONFIGURED", "could not obtain a Google Cloud access token", False) from None
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user_text}]}],
            "generationConfig": {"temperature": 0, "maxOutputTokens": settings.llm_max_output_tokens,
                                 "responseMimeType": "application/json"},
        }
        try:
            with httpx.Client(timeout=settings.llm_timeout_seconds, transport=HTTP_TRANSPORT) as client:
                response = client.post(url, headers=headers, json=body)
        except httpx.TimeoutException:
            raise ProviderError("LLM_TIMEOUT", "Vertex AI call timed out", True) from None
        except httpx.HTTPError:
            raise ProviderError("LLM_PROVIDER_ERROR", "Vertex AI connection failed", True) from None
        if response.status_code == 429 or response.status_code >= 500:
            raise ProviderError("LLM_PROVIDER_ERROR", f"Vertex AI returned HTTP {response.status_code}", True)
        if response.status_code in (401, 403):
            raise ProviderError("LLM_NOT_CONFIGURED", f"Vertex AI refused the credentials (HTTP {response.status_code})",
                                False)
        if response.status_code >= 400:
            raise ProviderError("LLM_PROVIDER_ERROR", f"Vertex AI returned HTTP {response.status_code}", False)
        data = response.json()
        if data.get("promptFeedback", {}).get("blockReason"):
            raise ProviderError("LLM_PROVIDER_ERROR", "Vertex AI blocked the prompt", False)
        candidates = data.get("candidates") or []
        if not candidates:
            raise ProviderError("LLM_PROVIDER_ERROR", "Vertex AI answer has no candidates", False)
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(part.get("text", "") for part in parts if isinstance(part, dict))
        usage = data.get("usageMetadata", {})
        return text, {"input_tokens": usage.get("promptTokenCount"), "output_tokens": usage.get("candidatesTokenCount")}
