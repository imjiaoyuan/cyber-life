"""DeepSeekClient over a stubbed openai SDK: typed error mapping, no network."""

from types import SimpleNamespace

import httpx2 as httpx
import openai
import pytest

from agent.model_client import (
    CompletionResult,
    DeepSeekClient,
    ModelError,
    ModelRejected,
    ModelTimeout,
    ModelUnavailable,
)

URL = "http://deepseek.test/v1"


_MISSING = object()


def sdk_response(content: str = "好的回答", *, usage: object = _MISSING, choices=None):
    if choices is None:
        choices = [SimpleNamespace(message=SimpleNamespace(content=content), finish_reason="stop")]
    if usage is _MISSING:
        usage = SimpleNamespace(prompt_tokens=11, completion_tokens=5)
    return SimpleNamespace(model="deepseek-chat", choices=choices, usage=usage)


def status_error(cls: type[openai.APIStatusError], code: int) -> openai.APIStatusError:
    request = httpx.Request("POST", URL)
    response = httpx.Response(code, request=request)
    return cls("api error", response=response, body=None)


class StubCompletions:
    outcome: object = None
    last_kwargs: dict = {}

    def create(self, **kwargs):
        StubCompletions.last_kwargs = kwargs
        outcome = self.outcome
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class StubOpenAI:
    init_kwargs: dict = {}
    completions: StubCompletions

    def __init__(self, **kwargs):
        StubOpenAI.init_kwargs = kwargs
        self.chat = SimpleNamespace(completions=StubOpenAI.completions)


@pytest.fixture
def wired(monkeypatch):
    StubOpenAI.init_kwargs = {}
    StubOpenAI.completions = StubCompletions()
    monkeypatch.setattr(openai, "OpenAI", StubOpenAI)
    return StubOpenAI


def make_client(config):
    return DeepSeekClient(config)


def messages():
    from agent.model_client import ChatMessage

    return [ChatMessage("system", "规则"), ChatMessage("user", "问题")]


def test_client_wired_with_config_values(config, wired):
    client = make_client(config)
    assert wired.init_kwargs["api_key"] == config.api_key
    assert wired.init_kwargs["base_url"] == config.base_url
    assert wired.init_kwargs["timeout"] == config.request_timeout_s
    assert wired.init_kwargs["max_retries"] == config.max_retries
    assert client is not None


def test_success_parses_content_and_usage(config, wired):
    wired.completions.outcome = sdk_response()
    result = make_client(config).complete(messages(), temperature=0.7, max_tokens=64)
    assert isinstance(result, CompletionResult)
    assert result.text == "好的回答"
    assert result.prompt_tokens == 11
    assert result.completion_tokens == 5
    assert result.finish_reason == "stop"
    assert StubCompletions.last_kwargs["temperature"] == 0.7
    assert StubCompletions.last_kwargs["max_tokens"] == 64


def test_empty_content_is_a_model_error_not_a_success(config, wired):
    wired.completions.outcome = sdk_response(content="  ")
    with pytest.raises(ModelError):
        make_client(config).complete(messages(), temperature=0.7, max_tokens=64)


def test_missing_usage_is_a_model_error(config, wired):
    wired.completions.outcome = sdk_response(usage=None)
    with pytest.raises(ModelError):
        make_client(config).complete(messages(), temperature=0.7, max_tokens=64)


def test_no_choices_is_a_model_error(config, wired):
    wired.completions.outcome = sdk_response(choices=[])
    with pytest.raises(ModelError):
        make_client(config).complete(messages(), temperature=0.7, max_tokens=64)


def test_timeout_maps_to_model_timeout(config, wired):
    request = httpx.Request("POST", URL)
    wired.completions.outcome = openai.APITimeoutError(request=request)
    with pytest.raises(ModelTimeout):
        make_client(config).complete(messages(), temperature=0.7, max_tokens=64)


def test_connection_error_maps_to_model_unavailable(config, wired):
    request = httpx.Request("POST", URL)
    wired.completions.outcome = openai.APIConnectionError(request=request)
    with pytest.raises(ModelUnavailable):
        make_client(config).complete(messages(), temperature=0.7, max_tokens=64)


def test_rate_limit_maps_to_model_unavailable(config, wired):
    wired.completions.outcome = status_error(openai.RateLimitError, 429)
    with pytest.raises(ModelUnavailable):
        make_client(config).complete(messages(), temperature=0.7, max_tokens=64)


def test_server_error_maps_to_model_unavailable(config, wired):
    wired.completions.outcome = status_error(openai.InternalServerError, 500)
    with pytest.raises(ModelUnavailable):
        make_client(config).complete(messages(), temperature=0.7, max_tokens=64)


def test_auth_error_maps_to_model_rejected(config, wired):
    wired.completions.outcome = status_error(openai.AuthenticationError, 401)
    with pytest.raises(ModelRejected):
        make_client(config).complete(messages(), temperature=0.7, max_tokens=64)


def test_bad_request_maps_to_model_rejected(config, wired):
    wired.completions.outcome = status_error(openai.BadRequestError, 400)
    with pytest.raises(ModelRejected):
        make_client(config).complete(messages(), temperature=0.7, max_tokens=64)
