"""OpenRouter adapter checks (decision D-047, doc/architecture/12 section 10.2a). No live call: httpx.MockTransport only."""
import json
from dataclasses import replace

import httpx
import pytest

from platform_svc.common.settings import Settings, get_settings
from platform_svc.llm import PROVIDER_NAMES, ProviderError, call_llm, make_provider
from platform_svc.llm import core as llm_core
from platform_svc.llm import openrouter

KEY = "test-openrouter-key"
OK = dict(llm_provider="openrouter", llm_base_url="https://openrouter.example/api/v1", openrouter_api_key=KEY,
          llm_model="vendor/model-test", llm_fallback_provider="none")


def _settings(**changes):
    return replace(get_settings(), **changes)


def _answer(payload, status=200):
    return lambda request: httpx.Response(status, json=payload)


def test_openrouter_is_a_known_provider():
    assert "openrouter" in PROVIDER_NAMES
    assert make_provider("openrouter").name == "openrouter"


def test_key_is_read_from_the_openrouter_apikey_variable(monkeypatch):
    monkeypatch.setenv("OpenRouter_APIkey", "from-env-file")
    monkeypatch.setenv("LLM_API_KEY", "not-this-one")
    settings = Settings()
    assert settings.openrouter_api_key == "from-env-file"


def test_model_stays_unset_for_a_real_provider_without_a_slug(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openrouter")
    monkeypatch.delenv("LLM_MODEL", raising=False)
    assert Settings().llm_model is None


def test_openrouter_request_shape(monkeypatch):
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["headers"] = dict(request.headers)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"model": "vendor/model-test-served",
                                         "choices": [{"message": {"content": '{"ok": true}'}}],
                                         "usage": {"prompt_tokens": 7, "completion_tokens": 2}})

    monkeypatch.setattr(openrouter, "HTTP_TRANSPORT", httpx.MockTransport(handler))
    settings = _settings(**OK, openrouter_site_url="https://site.example", openrouter_app_title="Test App")
    text, usage = openrouter.OpenRouterProvider().complete(settings, "SYS", "USER")
    assert text == '{"ok": true}'
    assert seen["url"] == "https://openrouter.example/api/v1/chat/completions"
    assert seen["headers"]["authorization"] == f"Bearer {KEY}"
    assert seen["headers"]["http-referer"] == "https://site.example"
    assert seen["headers"]["x-title"] == "Test App"
    assert seen["body"]["model"] == "vendor/model-test"
    assert seen["body"]["messages"][0] == {"role": "system", "content": "SYS"}
    assert seen["body"]["temperature"] == 0
    assert seen["body"]["response_format"] == {"type": "json_object"}  # JSON mode is the default
    assert usage == {"input_tokens": 7, "output_tokens": 2, "served_model": "vendor/model-test-served"}


def test_optional_attribution_headers_are_omitted_when_unset(monkeypatch):
    seen = {}

    def handler(request):
        seen["headers"] = dict(request.headers)
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    monkeypatch.setattr(openrouter, "HTTP_TRANSPORT", httpx.MockTransport(handler))
    settings = _settings(**OK, openrouter_site_url=None, openrouter_app_title=None)
    openrouter.OpenRouterProvider().complete(settings, "S", "U")
    assert "http-referer" not in seen["headers"] and "x-title" not in seen["headers"]


@pytest.mark.parametrize("missing", ["openrouter_api_key", "llm_model", "llm_base_url"])
def test_missing_configuration_is_reported_and_not_retried(missing):
    changes = dict(OK)
    changes[missing] = None
    with pytest.raises(ProviderError) as info:
        openrouter.OpenRouterProvider().complete(_settings(**changes), "S", "U")
    assert info.value.code == "LLM_NOT_CONFIGURED" and not info.value.transient


@pytest.mark.parametrize("status,transient", [(429, True), (503, True), (401, False), (402, False), (404, False)])
def test_http_errors_map_to_provider_error(monkeypatch, status, transient):
    monkeypatch.setattr(openrouter, "HTTP_TRANSPORT", httpx.MockTransport(_answer({"error": {"message": "x"}}, status)))
    with pytest.raises(ProviderError) as info:
        openrouter.OpenRouterProvider().complete(_settings(**OK), "S", "U")
    assert info.value.code == "LLM_PROVIDER_ERROR" and info.value.transient == transient


def test_timeout_maps_to_llm_timeout(monkeypatch):
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    monkeypatch.setattr(openrouter, "HTTP_TRANSPORT", httpx.MockTransport(handler))
    with pytest.raises(ProviderError) as info:
        openrouter.OpenRouterProvider().complete(_settings(**OK), "S", "U")
    assert info.value.code == "LLM_TIMEOUT" and info.value.transient


def test_error_object_in_a_200_answer_is_provider_error(monkeypatch):
    monkeypatch.setattr(openrouter, "HTTP_TRANSPORT", httpx.MockTransport(_answer({"error": {"message": "no route"}})))
    with pytest.raises(ProviderError) as info:
        openrouter.OpenRouterProvider().complete(_settings(**OK), "S", "U")
    assert info.value.code == "LLM_PROVIDER_ERROR" and not info.value.transient


def test_answering_model_is_recorded(monkeypatch):
    monkeypatch.setattr(openrouter, "HTTP_TRANSPORT", httpx.MockTransport(
        _answer({"model": "vendor/model-test-served", "choices": [{"message": {"content": "{}"}}]})))
    result = call_llm(_settings(**OK), "S", "U", None, "test")
    assert result.provider == "openrouter" and result.fallback is False
    assert result.model == "vendor/model-test-served"


def test_503_retries_then_falls_back_and_is_labelled(monkeypatch):
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(503, text="busy")

    monkeypatch.setattr(openrouter, "HTTP_TRANSPORT", httpx.MockTransport(handler))
    monkeypatch.setattr(llm_core.time, "sleep", lambda seconds: None)
    settings = _settings(**{**OK, "llm_fallback_provider": "mock", "llm_max_retries": 2})
    result = call_llm(settings, "S", '{"task": "x"}', lambda payload: '{"answer": 1}', "test")
    assert calls["n"] == 3  # first try plus two retries
    assert result.provider == "mock" and result.fallback is True
