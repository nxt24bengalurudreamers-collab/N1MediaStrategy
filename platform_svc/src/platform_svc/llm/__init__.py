"""LLM adapters for the platform (doc/architecture/12 section 10).

Each service picks its provider in its own .env file (LLM_PROVIDER):
bedrock (AWS Bedrock), dentsu_gpt (Dentsu GPT-compatible gateway), gcp_vertex (Google Cloud Vertex AI) or mock.
"""
from platform_svc.llm.core import (LLMFailed, LLMResult, MockResponder, PROVIDER_NAMES, ProviderError, call_llm, extract_json,
                   make_provider, prompt_sha256)

__all__ = ["LLMFailed", "LLMResult", "MockResponder", "PROVIDER_NAMES", "ProviderError", "call_llm",
           "extract_json", "make_provider", "prompt_sha256"]
