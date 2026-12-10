"""Deterministic offline provider (LLM_PROVIDER=mock). The responder gets the same payload a model would get."""
from __future__ import annotations

import json

from platform_svc.llm.core import ProviderError


class MockProvider:
    name = "mock"

    def __init__(self, responder):
        self.responder = responder

    def model_for(self, settings) -> str:
        return "mock-deterministic"

    def complete(self, settings, system: str, user_text: str) -> tuple[str, dict]:
        if self.responder is None:
            raise ProviderError("LLM_PROVIDER_ERROR", "mock provider has no responder for this task", False)
        return self.responder(json.loads(user_text)), {}
