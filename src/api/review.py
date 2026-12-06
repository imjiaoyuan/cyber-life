"""Authentication and bounded model use for a single-worker reviewer demo."""

import base64
import binascii
import hmac
import json
import os
import re
from collections import deque
from collections.abc import Mapping, Sequence
from contextvars import ContextVar
from dataclasses import dataclass, field
from threading import Lock
from time import monotonic

from agent.model_client import ChatMessage, CompletionResult, ModelClient, ModelError

review_actor: ContextVar[str | None] = ContextVar("review_actor", default=None)

_WINDOW_SECONDS = 60
_CALLS_PER_MINUTE = 6


@dataclass(frozen=True)
class ReviewSettings:
    """Only explicitly configured accounts and manifest bytes may serve the demo."""

    accounts: Mapping[str, bytes] = field(repr=False)
    manifest_sha256: str
    account_limit: int
    total_limit: int

    def authenticate(self, authorization: str) -> str | None:
        """Resolve valid Basic credentials to a server-assigned user ID."""
        scheme, _, encoded = authorization.partition(" ")
        if scheme.lower() != "basic" or not 1 <= len(encoded) <= 512:
            return None
        try:
            name, separator, supplied = (
                base64.b64decode(encoded, validate=True).decode("ascii").partition(":")
            )
        except binascii.Error, UnicodeDecodeError:
            return None
        expected = self.accounts.get(name)
        if (
            separator
            and expected is not None
            and hmac.compare_digest(supplied.encode("ascii"), expected)
        ):
            return f"reviewer:{name}"
        return None


def _positive_limit(name: str, default: str) -> int:
    try:
        value = int(os.environ.get(name, default))
    except ValueError as exc:
        raise RuntimeError(f"{name} must be a positive integer") from exc
    if value <= 0:
        raise RuntimeError(f"{name} must be a positive integer")
    return value


def load_review_settings() -> ReviewSettings | None:
    """Load the opt-in reviewer configuration; incomplete settings fail startup."""
    raw = os.environ.get("CYBERLIFE_REVIEW_ACCOUNTS")
    digest = os.environ.get("CYBERLIFE_REVIEW_MANIFEST_SHA256")
    if raw is None and digest is None:
        return None
    try:
        pairs = json.loads(raw or "", object_pairs_hook=list)
    except ValueError:
        raise RuntimeError("CYBERLIFE_REVIEW_ACCOUNTS must be a JSON object") from None
    if not raw or not raw.lstrip().startswith("{") or not isinstance(pairs, list) or not pairs:
        raise RuntimeError("CYBERLIFE_REVIEW_ACCOUNTS must be a non-empty JSON object")
    accounts: dict[str, bytes] = {}
    for name, password in pairs:
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}", name) or name in accounts:
            raise RuntimeError("reviewer account names must be valid and unique")
        if not isinstance(password, str) or not re.fullmatch(r"[!-~]{24,128}", password):
            raise RuntimeError("reviewer passwords must be 24–128 printable ASCII characters")
        encoded = password.encode("ascii")
        if encoded in accounts.values():
            raise RuntimeError("reviewer accounts must use distinct passwords")
        accounts[name] = encoded
    if digest is None or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise RuntimeError("CYBERLIFE_REVIEW_MANIFEST_SHA256 must be an approved SHA-256")
    return ReviewSettings(
        accounts=accounts,
        manifest_sha256=digest,
        account_limit=_positive_limit("CYBERLIFE_REVIEW_ACCOUNT_CALLS", "24"),
        total_limit=_positive_limit("CYBERLIFE_REVIEW_TOTAL_CALLS", "96"),
    )


class ReviewLimitReached(ModelError):
    """The authenticated account or demo has no model capacity for this call."""

    def __init__(self, *, retry_after: int | None = None) -> None:
        super().__init__("review_model_limit")
        self.retry_after = retry_after


class ReviewModelClient:
    """Count provider attempts, including summaries and failed provider calls."""

    def __init__(self, upstream: ModelClient, settings: ReviewSettings) -> None:
        self._upstream = upstream
        self._settings = settings
        self._lock = Lock()
        self._total = 0
        self._calls: dict[str, int] = {}
        self._recent: dict[str, deque[float]] = {}

    def complete(
        self, messages: Sequence[ChatMessage], *, temperature: float, max_tokens: int
    ) -> CompletionResult:
        actor = review_actor.get()
        if actor is None:
            raise ModelError("review_model_requires_authenticated_actor")
        with self._lock:
            used = self._calls.get(actor, 0)
            if used >= self._settings.account_limit or self._total >= self._settings.total_limit:
                raise ReviewLimitReached()
            now = monotonic()
            recent = self._recent.setdefault(actor, deque())
            while recent and now - recent[0] >= _WINDOW_SECONDS:
                recent.popleft()
            if len(recent) >= _CALLS_PER_MINUTE:
                raise ReviewLimitReached(retry_after=_WINDOW_SECONDS)
            self._calls[actor] = used + 1
            self._total += 1
            recent.append(now)
        return self._upstream.complete(messages, temperature=temperature, max_tokens=max_tokens)
