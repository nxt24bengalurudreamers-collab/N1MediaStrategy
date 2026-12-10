"""LLM adapter core: provider selection, retries, labelled fallback, JSON extraction (decision D-032).

A fallback answer is labelled fallback=True everywhere it is stored. Prompts and raw answers are written to the
run's output folder by the caller; they are never printed to logs.
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from typing import Callable

from platform_svc.common.helpers import log_event
from platform_svc.common.settings import Settings

MockResponder = Callable[[dict], str]
PROVIDER_NAMES = ("bedrock", "dentsu_gpt", "gcp_vertex", "openrouter", "mock")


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


def make_provider(name: str, responder: MockResponder | None = None):
    if name == "mock":
        from platform_svc.llm.mock import MockProvider
        return MockProvider(responder)
    if name == "bedrock":
        from platform_svc.llm.bedrock import BedrockProvider
        return BedrockProvider()
    if name == "dentsu_gpt":
        from platform_svc.llm.dentsu import DentsuGPTProvider
        return DentsuGPTProvider()
    if name == "gcp_vertex":
        from platform_svc.llm.gcp import GCPVertexProvider
        return GCPVertexProvider()
    if name == "openrouter":
        from platform_svc.llm.openrouter import OpenRouterProvider
        return OpenRouterProvider()
    raise ValueError(f"unknown LLM provider '{name}'; use one of {', '.join(PROVIDER_NAMES)}")


def prompt_sha256(system: str, user_text: str) -> str:
    return hashlib.sha256((system + "\n---\n" + user_text).encode("utf-8")).hexdigest()


def call_llm(settings: Settings, system: str, user_text: str, responder: MockResponder | None,
             purpose: str) -> LLMResult:
    names = [settings.llm_provider]
    if settings.llm_fallback_provider not in ("none", "", settings.llm_provider):
        names.append(settings.llm_fallback_provider)
    chain = [make_provider(name, responder) for name in names]
    last: ProviderError | None = None
    started = time.time()
    for index, provider in enumerate(chain):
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
                if attempt < retries:
                    time.sleep(min(2 ** attempt, 4))
                continue
            latency = int((time.time() - started) * 1000)
            served = usage.pop("served_model", None) or provider.model_for(settings)
            return LLMResult(text=text, provider=provider.name, model=served,
                             fallback=index > 0, latency_ms=latency, usage=usage)
    last_provider = chain[-1]
    raise LLMFailed(last.code if last else "LLM_PROVIDER_ERROR", last.message if last else "no provider answered",
                    last_provider.name, last_provider.model_for(settings), int((time.time() - started) * 1000))


def extract_json(text: str) -> dict:
    """Parse the first JSON object in a model answer. Accepts a fenced ```json block."""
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
