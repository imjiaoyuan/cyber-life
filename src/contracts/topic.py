"""Pinned topic material: one user-authorized modern source per session.

The topic text is untrusted modern material, never historical evidence. Structural
validation lives here so the HTTP body and the persisted snapshot share one shape;
role-forging guarding happens at the agent safety boundary (``guard_untrusted``).

``authorized`` must be explicitly true and a real JSON boolean: the caller confirms
they may use this text. It has no default, and StrictBool rejects coerced ``1`` /
``"true"`` values, so consent cannot be forged by type coercion.
"""

from datetime import datetime
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator

__all__ = ["TopicContentType", "TopicMaterial"]

TopicContentType = Literal["question", "answer", "article", "other"]


class TopicMaterial(BaseModel):
    """A validated, immutable topic snapshot pinned to one dialogue session."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    title: str = Field(min_length=1, max_length=300)
    url: str = Field(min_length=1, max_length=2000)
    content_type: TopicContentType
    author: str | None = Field(default=None, min_length=1, max_length=300)
    retrieved_at: str
    text: str = Field(min_length=1, max_length=20000)
    authorized: StrictBool

    @field_validator("title", "text")
    @classmethod
    def _check_non_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("topic title and text must not be blank")
        return value

    @field_validator("url")
    @classmethod
    def _check_url(cls, value: str) -> str:
        parts = urlsplit(value)
        if parts.scheme not in ("http", "https") or not parts.netloc:
            raise ValueError("topic url must be an absolute http/https URL")
        return value

    @field_validator("retrieved_at")
    @classmethod
    def _check_retrieved_at(cls, value: str) -> str:
        try:
            parsed = datetime.fromisoformat(value)
        except ValueError as exc:
            raise ValueError(f"topic retrieved_at is not ISO-8601: {value!r}") from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError(f"topic retrieved_at must be timezone-aware: {value!r}")
        return value

    @model_validator(mode="after")
    def _check_author_and_authorization(self) -> TopicMaterial:
        if self.content_type == "answer" and (self.author is None or not self.author.strip()):
            raise ValueError("topic author is required when content_type is 'answer'")
        if not self.authorized:
            raise ValueError("topic authorized must be true")
        return self
