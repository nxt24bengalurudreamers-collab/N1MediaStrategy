"""Platform checks: LLM adapter request shapes (no real keys), fallback labelling, PII rules, migrations, health, login."""
import json
from dataclasses import replace
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from platform_svc.common.db import get_engine, migrate
from platform_svc.llm import ProviderError, call_llm, LLMFailed
from platform_svc.llm import core as llm_core
from platform_svc.llm import bedrock, dentsu, gcp
from platform_svc.services.pii import scan_table
from platform_svc.common.settings import get_settings

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def _settings(**changes):
    return replace(get_settings(), **changes)


def test_dentsu_request_shape(monkeypatch):
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["headers"] = dict(request.headers)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"ok": true}'}}],
                                         "usage": {"prompt_tokens": 5, "completion_tokens": 3}})

    monkeypatch.setattr(dentsu, "HTTP_TRANSPORT", httpx.MockTransport(handler))
    settings = _settings(llm_base_url="https://gateway.example", llm_api_key="test-key", llm_model="gpt-deploy",
                         llm_api_version="2024-02-01", llm_service_line="line", llm_brand="brand", llm_project="proj")
    text, usage = dentsu.DentsuGPTProvider().complete(settings, "SYS", "USER")
    assert text == '{"ok": true}'
    assert seen["url"].startswith("https://gateway.example/openai/deployments/gpt-deploy/chat/completions")
    assert "api-version=2024-02-01" in seen["url"]
    assert seen["headers"]["ocp-apim-subscription-key"] == "test-key"
    assert seen["headers"]["x-service-line"] == "line"
    assert seen["body"]["messages"][0] == {"role": "system", "content": "SYS"}
    assert seen["body"]["temperature"] == 0
    assert usage == {"input_tokens": 5, "output_tokens": 3}


def test_dentsu_reports_missing_configuration():
    with pytest.raises(ProviderError) as info:
        dentsu.DentsuGPTProvider().complete(_settings(llm_base_url=None, llm_api_key=None), "S", "U")
    assert info.value.code == "LLM_NOT_CONFIGURED" and not info.value.transient


def test_gcp_vertex_request_shape(monkeypatch):
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": '{"a": 1}'}]}}],
                                         "usageMetadata": {"promptTokenCount": 7, "candidatesTokenCount": 2}})

    monkeypatch.setattr(gcp, "HTTP_TRANSPORT", httpx.MockTransport(handler))
    monkeypatch.setattr(gcp, "TOKEN_SOURCE", lambda settings: "token-test")
    settings = _settings(gcp_project_id="proj-1", gcp_location="europe-west4", llm_model="gemini-test")
    text, usage = gcp.GCPVertexProvider().complete(settings, "SYS", "USER")
    assert text == '{"a": 1}'
    assert seen["url"] == ("https://europe-west4-aiplatform.googleapis.com/v1/projects/proj-1/locations/europe-west4/"
                           "publishers/google/models/gemini-test:generateContent")
    assert seen["auth"] == "Bearer token-test"
    assert seen["body"]["systemInstruction"]["parts"][0]["text"] == "SYS"
    assert seen["body"]["generationConfig"]["responseMimeType"] == "application/json"
    assert usage == {"input_tokens": 7, "output_tokens": 2}


def test_gcp_reports_missing_project():
    with pytest.raises(ProviderError) as info:
        gcp.GCPVertexProvider().complete(_settings(gcp_project_id=None, llm_model="gemini"), "S", "U")
    assert info.value.code == "LLM_NOT_CONFIGURED"


def test_bedrock_converse_shape(monkeypatch):
    import boto3
    from botocore.stub import Stubber
    client = boto3.client("bedrock-runtime", region_name="us-east-1",
                          aws_access_key_id="test", aws_secret_access_key="test")
    settings = _settings(llm_model="anthropic.claude-test", aws_region="us-east-1")
    stubber = Stubber(client)
    stubber.add_response("converse", {"output": {"message": {"role": "assistant", "content": [{"text": '{"b": 2}'}]}},
                                      "stopReason": "end_turn", "usage": {"inputTokens": 4, "outputTokens": 6, "totalTokens": 10}, "metrics": {"latencyMs": 12}},
                         {"modelId": "anthropic.claude-test", "system": [{"text": "SYS"}],
                          "messages": [{"role": "user", "content": [{"text": "USER"}]}],
                          "inferenceConfig": {"maxTokens": settings.llm_max_output_tokens, "temperature": 0}})
    stubber.activate()
    monkeypatch.setattr(bedrock, "CLIENT_FACTORY", lambda s: client)
    text, usage = bedrock.BedrockProvider().complete(settings, "SYS", "USER")
    assert text == '{"b": 2}'
    assert usage == {"input_tokens": 4, "output_tokens": 6}
    stubber.assert_no_pending_responses()


def test_transient_errors_retry_then_fail(monkeypatch):
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(503, text="busy")

    monkeypatch.setattr(dentsu, "HTTP_TRANSPORT", httpx.MockTransport(handler))
    monkeypatch.setattr(llm_core.time, "sleep", lambda seconds: None)
    settings = _settings(llm_provider="dentsu_gpt", llm_fallback_provider="none", llm_max_retries=2,
                         llm_base_url="https://gateway.example", llm_api_key="k", llm_model="m",
                         llm_api_version="v")
    with pytest.raises(LLMFailed) as info:
        call_llm(settings, "S", "{}", None, "test")
    assert info.value.code == "LLM_PROVIDER_ERROR"
    assert calls["n"] == 3  # first try plus two retries


def test_fallback_answer_is_labelled(monkeypatch):
    settings = _settings(llm_provider="dentsu_gpt", llm_fallback_provider="mock", llm_base_url=None, llm_api_key=None,
                         llm_model="m", llm_api_version=None)
    result = call_llm(settings, "S", '{"task": "x"}', lambda payload: '{"answer": 1}', "test")
    assert result.provider == "mock" and result.fallback is True
    assert result.model == "mock-deterministic"


def test_pii_rules_flag_contact_data_not_ids():
    headers = ["Advertiser ID", "Contact email", "Card"]
    rows = [[9216563, "anna.example@mail.com", "4111 1111 1111 1111"], [1000001, "", ""]]
    findings = scan_table(headers, rows)
    kinds = {(f["column"], f["kind"]) for f in findings}
    assert ("Contact email", "email") in kinds
    assert ("Card", "card_number") in kinds
    assert not any(f["column"] == "Advertiser ID" for f in findings)


def test_pii_fixture_is_blocked_and_clean_sample_passes():
    import csv
    blocked = list(csv.reader((FIXTURES / "pii_contacts.csv").read_text(encoding="utf-8").splitlines()))
    assert scan_table(blocked[0], blocked[1:]) != []
    clean = list(csv.reader((FIXTURES / "clean_daily_sample.csv").read_text(encoding="utf-8").splitlines()))
    assert scan_table(clean[0], clean[1:]) == []


def test_migrations_are_idempotent():
    assert migrate(get_engine(get_settings())) == []


def test_health_and_login_on_the_platform_app():
    from platform_svc.main import app
    client = TestClient(app)
    health = client.get("/health").json()
    assert health["service"] == "platform_svc" and health["status"] == "ok"
    response = client.post("/api/platform/v1/auth/login", json={"username": "nike.planner", "password": "wrong-pass-x"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"
