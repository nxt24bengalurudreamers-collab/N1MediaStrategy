"""AWS Bedrock adapter, Converse API (LLM_PROVIDER=bedrock). Credentials come from the AWS default chain
(AWS_PROFILE, environment or role). CLIENT_FACTORY is None in production; tests may replace it with a stubbed client.
"""
from __future__ import annotations

from platform_svc.llm.core import ProviderError

CLIENT_FACTORY = None


class BedrockProvider:
    name = "bedrock"

    def model_for(self, settings) -> str:
        return settings.llm_model or "not-set"

    def _client(self, settings):
        if CLIENT_FACTORY is not None:
            return CLIENT_FACTORY(settings)
        import boto3
        from botocore.config import Config
        return boto3.client("bedrock-runtime", region_name=settings.aws_region,
                            config=Config(read_timeout=settings.llm_timeout_seconds, connect_timeout=10,
                                          retries={"max_attempts": 1}))

    def complete(self, settings, system: str, user_text: str) -> tuple[str, dict]:
        if not settings.llm_model:
            raise ProviderError("LLM_NOT_CONFIGURED", "LLM_MODEL (a Bedrock model or inference profile id) is required",
                                False)
        client = self._client(settings)
        try:
            response = client.converse(
                modelId=settings.llm_model,
                system=[{"text": system}],
                messages=[{"role": "user", "content": [{"text": user_text}]}],
                inferenceConfig={"maxTokens": settings.llm_max_output_tokens, "temperature": 0},
            )
        except Exception as exc:  # botocore raises many classes; map by name and never echo the message
            name = type(exc).__name__
            if "Timeout" in name:
                raise ProviderError("LLM_TIMEOUT", "model call timed out", True) from None
            if "Throttl" in name or "ServiceUnavailable" in name or "ModelNotReady" in name:
                raise ProviderError("LLM_PROVIDER_ERROR", "model throttled or unavailable", True) from None
            if "Credentials" in name or "NoRegion" in name:
                raise ProviderError("LLM_NOT_CONFIGURED", "AWS credentials or region are not configured", False) from None
            raise ProviderError("LLM_PROVIDER_ERROR", f"model call failed ({name})", False) from None
        parts = response.get("output", {}).get("message", {}).get("content", [])
        text = "".join(part.get("text", "") for part in parts if "text" in part)
        usage = response.get("usage", {})
        return text, {"input_tokens": usage.get("inputTokens"), "output_tokens": usage.get("outputTokens")}
