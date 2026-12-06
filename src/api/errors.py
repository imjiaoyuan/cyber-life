"""Translation of typed agent exceptions into HTTP errors (docs/http-seams.md table).

The routes call :func:`as_http_error` from an ``except`` block; anything unmapped is
re-raised so an unknown failure stays a 500 instead of being disguised as a 4xx.
"""

from collections.abc import Sequence

from fastapi import HTTPException

from agent import (
    CharacterMismatch,
    ContextBudgetError,
    MemoryNotFound,
    MemoryStateConflict,
    ModelError,
    ModernMaterial,
    OutputPolicyViolation,
    SessionNotFound,
    UserMismatch,
)
from agent.model_client import ModelRejected, ModelTimeout, ModelUnavailable
from agent.safety import UntrustedContentError
from contracts.api import ModernMaterialIn

from .review import ReviewLimitReached

__all__ = ["OutputPolicyError", "as_http_error", "build_modern_material"]

# The facade raises OutputPolicyViolation with ", ".join(check_output violations) as
# its message and does not expose the tuple itself, so the codes are read back from
# that fixed prefix. An unexpected message yields the generic code, never a code that
# never existed.
_VIOLATION_PREFIX = "answer violated output policy: "


class OutputPolicyError(HTTPException):
    """422 carrying violation codes; FastAPI's default handler emits only ``detail``."""

    def __init__(self, violations: Sequence[str]) -> None:
        super().__init__(status_code=422, detail="output_policy")
        self.violations = list(violations)


def as_http_error(exc: Exception) -> HTTPException:
    """Map one typed agent exception; unknown types are re-raised (never swallowed)."""
    if isinstance(exc, OutputPolicyViolation):
        return OutputPolicyError(_violations_from(exc))
    if isinstance(exc, UntrustedContentError):
        return HTTPException(status_code=422, detail=str(exc))
    if isinstance(exc, MemoryStateConflict):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, (SessionNotFound, MemoryNotFound)):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, (UserMismatch, CharacterMismatch)):
        return HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, ContextBudgetError):
        return HTTPException(status_code=413, detail=str(exc))
    if isinstance(exc, ReviewLimitReached):
        headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after is not None else None
        return HTTPException(status_code=429, detail=str(exc), headers=headers)
    # ModelTimeout and ModelUnavailable are subclasses of ModelError, so they must be
    # tested before the base class to keep their distinct 503 status.
    if isinstance(exc, (ModelTimeout, ModelUnavailable)):
        return HTTPException(status_code=503, detail=str(exc))
    if isinstance(exc, (ModelRejected, ModelError)):
        return HTTPException(status_code=502, detail=str(exc))
    raise exc


def _violations_from(exc: OutputPolicyViolation) -> list[str]:
    message = str(exc)
    if not message.startswith(_VIOLATION_PREFIX):
        return ["output_policy"]
    tail = message[len(_VIOLATION_PREFIX) :]
    violations = [item.strip() for item in tail.split(",") if item.strip()]
    return violations or ["output_policy"]


def build_modern_material(payload: ModernMaterialIn | None) -> ModernMaterial | None:
    """Construct the facade's validated material, mapping construction errors to 422."""
    if payload is None:
        return None
    try:
        return ModernMaterial(**payload.model_dump())
    except (ValueError, UntrustedContentError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
