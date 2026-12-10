"""LLM adapters (12 section 10). Providers: bedrock (primary, Claude), dentsu_gpt (Dentsu gateway), mock.

call_llm() runs the primary provider with transient-error retries, then the fallback provider if
LLM_FALLBACK_PROVIDER is set. A fallback answer is labelled fallback=True everywhere it is stored.
Prompts and raw answers are never printed to logs; they are written to the run's output folder.
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from typing import Callable

import httpx

from .common import log_event
from .settings import Settings

MockResponder = Callable[[dict], str]


class ProviderError(Exception):
    def __init__(self, code: str, message: str, transient: bool):
        super().__init__(message)
        self.code = code
        self.message = message
        self.transient = transient


class LLMFailed(Exception):
    def __init__(self, code: str, message: str, provider: str, model: str, latency_ms: int):
        super().__init__(message)
        self.code = code
        self.message = message
        self.provider = provider
        self.model = model
        self.latency_ms = latency_ms


@dataclass
class LLMResult:
    text: str
    provider: str
    model: str
    fallback: bool
    latency_ms: int
    usage: dict


class MockProvider:
    """Deterministic. The responder builds the answer from the same payload the real model would see."""

    name = "mock"

    def __init__(self, responder: MockResponder | None):
        self.model = "mock-deterministic"
        self.responder = responder

    def complete(self, settings: Settings, system: str, user_text: str) -> tuple[str, dict]:
        if self.responder is None:
            raise ProviderError("LLM_PROVIDER_ERROR", "mock provider has no responder for this task", False)
        return self.responder(json.loads(user_text)), {}


class BedrockProvider:
    name = "bedrock"

    def complete(self, settings: Settings, system: str, user_text: str) -> tuple[str, dict]:
        if not settings.llm_model or not settings.aws_region:
            raise ProviderError("LLM_NOT_CONFIGURED", "LLM_MODEL and AWS_REGION are required for bedrock", False)
        import boto3
        from botocore.config import Config
        client = boto3.client("bedrock-runtime", region_name=settings.aws_region,
                              config=Config(read_timeout=settings.llm_timeout_seconds,
                                            connect_timeout=10, retries={"max_attempts": 1}))
        try:
            response = client.converse(
                modelId=settings.llm_model,
                system=[{"text": system}],
                messages=[{"role": "user", "content": [{"text": user_text}]}],
                inferenceConfig={"maxTokens": settings.llm_max_output_tokens, "temperature": 0},
            )
        except Exception as exc:  # botocore raises many classes; map by name, never echo the message
            name = type(exc).__name__
            if "Timeout" in name:
                raise ProviderError("LLM_TIMEOUT", "model call timed out", True) from None
            if "Throttl" in name or "ServiceUnavailable" in name or "ModelNotReady" in name:
                raise ProviderError("LLM_PROVIDER_ERROR", "model throttled or unavailable", True) from None
            raise ProviderError("LLM_PROVIDER_ERROR", f"model call failed ({name})", False) from None
        parts = response.get("output", {}).get("message", {}).get("content", [])
        text = "".join(part.get("text", "") for part in parts if "text" in part)
        usage = response.get("usage", {})
        return text, {"input_tokens": usage.get("inputTokens"), "output_tokens": usage.get("outputTokens")}


class DentsuGPTProvider:
    """Dentsu GPT-compatible gateway, using the gateway's request convention.

    The model is in the URL path, the key is in Ocp-Apim-Subscription-Key, and the answer is
    choices[0].message.content.
    """

    name = "dentsu_gpt"

    def complete(self, settings: Settings, system: str, user_text: str) -> tuple[str, dict]:
        missing = [n for n, v in (("LLM_BASE_URL", settings.llm_base_url), ("LLM_API_KEY", settings.llm_api_key),
                                  ("LLM_MODEL", settings.llm_model), ("LLM_API_VERSION", settings.llm_api_version))
                   if not v]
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
            response = httpx.post(url, headers=headers, json=body, timeout=settings.llm_timeout_seconds)
        except httpx.TimeoutException:
            raise ProviderError("LLM_TIMEOUT", "gateway call timed out", True) from None
        except httpx.HTTPError:
            raise ProviderError("LLM_PROVIDER_ERROR", "gateway connection failed", True) from None
        if response.status_code == 429 or response.status_code >= 500:
            raise ProviderError("LLM_PROVIDER_ERROR", f"gateway returned HTTP {response.status_code}", True)
        if response.status_code >= 400:
            raise ProviderError("LLM_PROVIDER_ERROR", f"gateway returned HTTP {response.status_code}", False)
        data = response.json()
        content = data["choices"][0]["message"]["content"]
        if isinstance(content, list):
            content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
        usage = data.get("usage", {})
        return content, {"input_tokens": usage.get("prompt_tokens"), "output_tokens": usage.get("completion_tokens")}


def _provider(name: str, responder: MockResponder | None):
    if name == "mock":
        return MockProvider(responder)
    if name == "bedrock":
        return BedrockProvider()
    if name == "dentsu_gpt":
        return DentsuGPTProvider()
    raise ValueError(f"unknown LLM provider: {name}")


def prompt_sha256(system: str, user_text: str) -> str:
    return hashlib.sha256((system + "\n---\n" + user_text).encode("utf-8")).hexdigest()


def call_llm(settings: Settings, system: str, user_text: str, responder: MockResponder | None,
             purpose: str) -> LLMResult:
    chain = [_provider(settings.llm_provider, responder)]
    if settings.llm_fallback_provider not in ("none", "", settings.llm_provider):
        chain.append(_provider(settings.llm_fallback_provider, responder))
    last: ProviderError | None = None
    last_provider = chain[0]
    started = time.time()
    for index, provider in enumerate(chain):
        last_provider = provider
        retries = settings.llm_max_retries if provider.name != "mock" else 0
        for attempt in range(retries + 1):
            started = time.time()
            try:
                text, usage = provider.complete(settings, system, user_text)
            except ProviderError as exc:
                last = exc
                log_event("llm_attempt_failed", purpose=purpose, provider=provider.name, code=exc.code,
                          attempt=attempt + 1)
                if not exc.transient:
                    break
                time.sleep(min(2 ** attempt, 4) if retries else 0)
                continue
            model = provider.model if hasattr(provider, "model") else settings.llm_model
            if provider.name == "mock":
                model = "mock-deterministic"
            latency = int((time.time() - started) * 1000)
            return LLMResult(text=text, provider=provider.name, model=model, fallback=index > 0,
                             latency_ms=latency, usage=usage)
    latency = int((time.time() - started) * 1000)
    code = last.code if last else "LLM_PROVIDER_ERROR"
    raise LLMFailed(code, last.message if last else "no provider answered", last_provider.name,
                    settings.llm_model, latency)


def extract_json(text: str) -> dict:
    """Parse the first JSON object in a model answer. Accepts a ```json fenced block."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:]
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("no JSON object in model output")
    parsed = json.loads(cleaned[start:end + 1])
    if not isinstance(parsed, dict):
        raise ValueError("model output is not a JSON object")
    return parsed
