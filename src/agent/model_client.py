"""Model client: the only module allowed to make network calls (chat completions).

Wraps the OpenAI-compatible SDK (verified against openai 3.14.1 installed on this
machine) and maps SDK exceptions onto the typed ModelError family, so callers never
see SDK types. Retry policy is delegated to the SDK's built-in backoff via
``max_retries``. Message content and the API key are never logged.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol, cast

import openai
from openai.types.chat import ChatCompletionMessageParam

from .config import AgentConfig
from .log import get_logger

logger = get_logger(__name__)

_ALLOWED_ROLES = frozenset({"system", "user", "assistant"})


@dataclass(frozen=True)
class ChatMessage:
    """One message in a chat completion request; role ∈ {"system","user","assistant"}."""

    role: str
    content: str

    def __post_init__(self) -> None:
        if self.role not in _ALLOWED_ROLES:
            raise ValueError(f"invalid message role: {self.role!r}")


@dataclass(frozen=True)
class CompletionResult:
    """One completion response with the token usage actually reported by the API."""

    text: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    finish_reason: str


class ModelError(Exception):
    """Base error for chat-completion failures."""


class ModelUnavailable(ModelError):
    """Connection failure or rate limit, after the SDK's retries were exhausted."""


class ModelTimeout(ModelError):
    """The request exceeded the configured timeout."""


class ModelRejected(ModelError):
    """The API refused the request (auth, bad request, other 4xx statuses)."""


class ModelClient(Protocol):
    """Typed interface every model backend must satisfy; backends match structurally."""

    def complete(
        self, messages: Sequence[ChatMessage], *, temperature: float, max_tokens: int
    ) -> CompletionResult: ...


class DeepSeekClient:
    """ModelClient over the OpenAI-compatible chat-completions endpoint."""

    def __init__(self, config: AgentConfig) -> None:
        self._config = config
        self._client = openai.OpenAI(
            api_key=config.api_key,
            base_url=config.base_url,
            timeout=config.request_timeout_s,
            max_retries=config.max_retries,
        )

    def complete(
        self, messages: Sequence[ChatMessage], *, temperature: float, max_tokens: int
    ) -> CompletionResult:
        try:
            # The SDK's message param is a union of TypedDicts; our plain role/content
            # dicts match it structurally, so this boundary cast is exact, not a shim.
            wire_messages = cast(
                "list[ChatCompletionMessageParam]",
                [{"role": m.role, "content": m.content} for m in messages],
            )
            response = self._client.chat.completions.create(
                model=self._config.model,
                messages=wire_messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
        except openai.APITimeoutError as exc:  # subclass of APIConnectionError, catch first
            raise ModelTimeout(f"model request timed out: model={self._config.model}") from exc
        except openai.APIConnectionError as exc:
            raise ModelUnavailable(
                f"model unreachable after retries: model={self._config.model}"
            ) from exc
        except openai.RateLimitError as exc:
            raise ModelUnavailable(
                f"model rate limited after retries: model={self._config.model}"
            ) from exc
        except openai.APIStatusError as exc:
            # Residual HTTP statuses: 5xx means the service failed (unavailable),
            # everything else is the API refusing the request.
            if exc.status_code >= 500:
                raise ModelUnavailable(
                    f"model server error after retries: model={self._config.model}"
                ) from exc
            raise ModelRejected(
                f"model rejected request: model={self._config.model} status={exc.status_code}"
            ) from exc
        except openai.OpenAIError as exc:  # residual SDK error: still typed, never swallowed
            raise ModelError(f"model request failed: model={self._config.model}") from exc

        if not response.choices:
            raise ModelError(f"model returned no choices: model={response.model}")
        choice = response.choices[0]
        content = choice.message.content
        if not (content and content.strip()):
            raise ModelError(f"model returned empty content: model={response.model}")
        if response.usage is None:
            raise ModelError(f"model returned no usage metadata: model={response.model}")

        result = CompletionResult(
            text=content,
            model=response.model,
            prompt_tokens=response.usage.prompt_tokens,
            completion_tokens=response.usage.completion_tokens,
            finish_reason=choice.finish_reason or "",
        )
        # Usage log only: no message content, no api key, no completion text.
        logger.info(
            "model completion model=%s prompt_tokens=%d completion_tokens=%d finish_reason=%s",
            result.model,
            result.prompt_tokens,
            result.completion_tokens,
            result.finish_reason,
        )
        return result
