"""HTTP request/response shapes (Part 1-owned artifact; docs/http-seams.md).

Every model forbids unknown fields, so a client typo is a 422 instead of being
silently dropped. ``from_attributes`` models are validated directly from the
agent's row dataclasses; nothing raw crosses the HTTP boundary.
"""

from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .topic import TopicMaterial

__all__ = [
    "CharacterOut",
    "ChatOut",
    "ChatRequest",
    "EvidenceOut",
    "HealthOut",
    "MemoryAction",
    "MemoryOut",
    "ModernMaterialIn",
    "PersonaSectionOut",
    "SessionCreate",
    "SessionOut",
    "SimulatedPeriodOut",
    "TopicMaterial",
    "TurnOut",
    "ViewerOut",
]


class ViewerOut(BaseModel):
    """A protected account ID, or null for a loopback development visitor."""

    user_id: str | None


class SessionCreate(BaseModel):
    """Open a new session for a user, optionally pinning one authorized topic."""

    model_config = ConfigDict(extra="forbid")

    user_id: str = Field(min_length=1, max_length=128)
    topic: TopicMaterial | None = None


class SessionOut(BaseModel):
    """A stored session as returned to the client."""

    model_config = ConfigDict(from_attributes=True, extra="forbid")

    session_id: str
    character_id: str
    character_version: str
    user_id: str
    created_at: str
    topic: TopicMaterial | None = None


class ModernMaterialIn(BaseModel):
    """User-provided modern material; the facade validates it again on construction."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    url: str
    retrieved_at: str
    text: str = Field(min_length=1, max_length=20000)

    @field_validator("url")
    @classmethod
    def _check_url(cls, value: str) -> str:
        parts = urlsplit(value)
        if parts.scheme not in ("http", "https") or not parts.netloc:
            raise ValueError("modern material url must be an absolute http/https URL")
        return value


class ChatRequest(BaseModel):
    """One player message, optionally carrying modern material for that turn."""

    model_config = ConfigDict(extra="forbid")

    user_id: str
    text: str = Field(min_length=1, max_length=8000)
    modern_material: ModernMaterialIn | None = None


class MemoryOut(BaseModel):
    """A memory record as returned to the client."""

    model_config = ConfigDict(from_attributes=True, extra="forbid")

    memory_id: str
    user_id: str
    character_id: str
    scope: str
    content: str
    status: str
    created_at: str
    decided_at: str | None
    expires_at: str | None


class ChatOut(BaseModel):
    """One completed dialogue turn: answer, citations, usage, memory candidates."""

    model_config = ConfigDict(extra="forbid")

    session_id: str
    turn_id: str
    answer: str
    citations: list[str]
    memory_candidates: list[MemoryOut]
    prompt_tokens: int
    completion_tokens: int


class TurnOut(BaseModel):
    """One stored turn, with its citation ids parsed from the row's JSON column."""

    model_config = ConfigDict(extra="forbid")

    turn_id: str
    role: str
    text: str
    citations: list[str]
    prompt_tokens: int | None
    completion_tokens: int | None
    model: str | None
    created_at: str


class MemoryAction(BaseModel):
    """The user acting on a memory record."""

    model_config = ConfigDict(extra="forbid")

    user_id: str


class HealthOut(BaseModel):
    """Liveness probe with the loaded character identity."""

    model_config = ConfigDict(extra="forbid")

    status: str
    character_id: str
    persona_version: str


class SimulatedPeriodOut(BaseModel):
    """The released life stage or time range being simulated."""

    model_config = ConfigDict(extra="forbid")

    label: str
    start: str | None
    end: str | None


class PersonaSectionOut(BaseModel):
    """One reviewed persona section; text and claims are public release material."""

    model_config = ConfigDict(extra="forbid")

    key: str
    title: str
    text: str
    claim_ids: list[str]


class EvidenceOut(BaseModel):
    """One reviewed evidence claim from the public release index."""

    model_config = ConfigDict(extra="forbid")

    claim_id: str
    text: str
    source_ref: str
    confidence: str
    period: str


class CharacterOut(BaseModel):
    """Safe, public metadata of the loaded character release.

    Checksums and anything outside the released manifest are never exposed. The
    manifest has no separate disputes field, so none is invented here;
    ``knowledge_boundary`` is returned as released.
    """

    model_config = ConfigDict(extra="forbid")

    schema_version: int
    character_id: str
    display_name: str
    language: str
    persona_version: str
    simulated_period: SimulatedPeriodOut
    knowledge_boundary: str
    persona_sections: list[PersonaSectionOut]
    evidence_index: list[EvidenceOut]
