"""HTTP routes under ``/api/v1``.

Routes hold no agent internals: they talk to ``app.state.core`` (the facade), to the
typed read-only repositories for listings the facade does not expose, and to
``contracts.api`` schemas. All SQL lives in the store repositories; routes never
issue queries themselves.
"""

import json
from typing import Literal

from fastapi import APIRouter, HTTPException, Request

from agent import (
    AgentCore,
    CharacterMismatch,
    ContextBudgetError,
    MemoryNotFound,
    MemoryStateConflict,
    ModelError,
    OutputPolicyViolation,
    SessionNotFound,
    UntrustedContentError,
    UserMismatch,
)
from agent.log import get_logger
from agent.store.repos import MemoryRepo, SessionRepo, TurnRepo
from agent.store.schema import SessionRow, Store, TurnRow
from contracts.api import (
    CharacterOut,
    ChatOut,
    ChatRequest,
    EvidenceOut,
    HealthOut,
    MemoryAction,
    MemoryOut,
    PersonaSectionOut,
    SessionCreate,
    SessionOut,
    SimulatedPeriodOut,
    TurnOut,
    ViewerOut,
)
from contracts.release import CharacterManifest
from contracts.topic import TopicMaterial

from .errors import as_http_error, build_modern_material
from .review import review_actor

__all__ = ["router"]

logger = get_logger(__name__)

router = APIRouter(prefix="/api/v1")

MemoryStatus = Literal["candidate", "confirmed", "withdrawn"]


def _core(request: Request) -> AgentCore:
    core: AgentCore = request.app.state.core
    return core


def _store(request: Request) -> Store:
    store: Store = request.app.state.store
    return store


def _manifest(request: Request) -> CharacterManifest:
    manifest: CharacterManifest = request.app.state.manifest
    return manifest


def _user_id(supplied: str) -> str:
    actor = review_actor.get()
    if actor is None:
        return supplied
    if supplied != actor:
        raise HTTPException(status_code=403, detail="review_identity_mismatch")
    return actor


def _owned_session(store: Store, session_id: str, user_id: str) -> SessionRow:
    row = SessionRepo(store).get(session_id)
    if row is None:
        raise as_http_error(SessionNotFound(f"session not found: {session_id}"))
    if row.user_id != user_id:
        raise as_http_error(UserMismatch(f"user {user_id} does not own session {session_id}"))
    return row


def _session_out(row: SessionRow, topic: TopicMaterial | None) -> SessionOut:
    return SessionOut(
        session_id=row.session_id,
        character_id=row.character_id,
        character_version=row.character_version,
        user_id=row.user_id,
        created_at=row.created_at,
        topic=topic,
    )


def _character_out(manifest: CharacterManifest) -> CharacterOut:
    return CharacterOut(
        schema_version=manifest.schema_version,
        character_id=manifest.character_id,
        display_name=manifest.display_name,
        language=manifest.language,
        persona_version=manifest.persona_version,
        simulated_period=SimulatedPeriodOut(
            label=manifest.simulated_period.label,
            start=manifest.simulated_period.start,
            end=manifest.simulated_period.end,
        ),
        knowledge_boundary=manifest.knowledge_boundary,
        persona_sections=[
            PersonaSectionOut(
                key=section.key,
                title=section.title,
                text=section.text,
                claim_ids=list(section.claim_ids),
            )
            for section in manifest.persona_sections
        ],
        evidence_index=[
            EvidenceOut(
                claim_id=ref.claim_id,
                text=ref.text,
                source_ref=ref.source_ref,
                confidence=ref.confidence,
                period=ref.period,
            )
            for ref in manifest.evidence_index
        ],
    )


def _turn_out(row: TurnRow) -> TurnOut:
    return TurnOut(
        turn_id=row.turn_id,
        role=row.role,
        text=row.text,
        citations=list(json.loads(row.citation_ids)),
        prompt_tokens=row.prompt_tokens,
        completion_tokens=row.completion_tokens,
        model=row.model,
        created_at=row.created_at,
    )


@router.get("/health", response_model=HealthOut)
def health(request: Request) -> HealthOut:
    manifest = _manifest(request)
    return HealthOut(
        status="ok",
        character_id=manifest.character_id,
        persona_version=manifest.persona_version,
    )


@router.get("/character", response_model=CharacterOut)
def character(request: Request) -> CharacterOut:
    return _character_out(_manifest(request))


@router.get("/viewer", response_model=ViewerOut)
def viewer() -> ViewerOut:
    return ViewerOut(user_id=review_actor.get())


@router.post("/sessions", response_model=SessionOut, status_code=201)
def create_session(payload: SessionCreate, request: Request) -> SessionOut:
    core = _core(request)
    user_id = _user_id(payload.user_id)
    try:
        row = core.create_session(user_id, topic=payload.topic)
        topic = core.get_topic(row.session_id, user_id)
    except (UntrustedContentError, ContextBudgetError) as exc:
        raise as_http_error(exc) from exc
    logger.info("session created session=%s topic=%s", row.session_id, topic is not None)
    return _session_out(row, topic)


@router.get("/sessions/{session_id}", response_model=SessionOut)
def get_session(session_id: str, user_id: str, request: Request) -> SessionOut:
    user_id = _user_id(user_id)
    row = _owned_session(_store(request), session_id, user_id)
    try:
        topic = _core(request).get_topic(session_id, user_id)
    except (SessionNotFound, UserMismatch) as exc:
        raise as_http_error(exc) from exc
    return _session_out(row, topic)


@router.get("/sessions/{session_id}/turns", response_model=list[TurnOut])
def list_turns(session_id: str, user_id: str, request: Request) -> list[TurnOut]:
    store = _store(request)
    _owned_session(store, session_id, _user_id(user_id))
    rows = TurnRepo(store).list_for_session(session_id)
    logger.info("turns listed session=%s count=%d", session_id, len(rows))
    return [_turn_out(row) for row in rows]


@router.post(
    "/sessions/{session_id}/chat",
    response_model=ChatOut,
    responses={429: {"description": "Reviewer model limit reached"}},
)
def chat(session_id: str, payload: ChatRequest, request: Request) -> ChatOut:
    material = build_modern_material(payload.modern_material)
    try:
        result = _core(request).chat(
            session_id, _user_id(payload.user_id), payload.text, modern_material=material
        )
    except (
        SessionNotFound,
        UserMismatch,
        CharacterMismatch,
        OutputPolicyViolation,
        ContextBudgetError,
        ModelError,
        UntrustedContentError,
    ) as exc:
        raise as_http_error(exc) from exc
    logger.info(
        "chat completed session=%s assistant_turn=%s citations=%d",
        result.session_id,
        result.turn_id,
        len(result.citations),
    )
    return ChatOut(
        session_id=result.session_id,
        turn_id=result.turn_id,
        answer=result.answer,
        citations=list(result.citations),
        memory_candidates=[MemoryOut.model_validate(row) for row in result.memory_candidates],
        prompt_tokens=result.prompt_tokens,
        completion_tokens=result.completion_tokens,
    )


@router.get("/users/{user_id}/memories", response_model=list[MemoryOut])
def list_memories(
    user_id: str,
    request: Request,
    status: MemoryStatus | None = None,
    character_id: str | None = None,
) -> list[MemoryOut]:
    rows = MemoryRepo(_store(request)).list_for_user(
        _user_id(user_id), status=status, character_id=character_id
    )
    memories = [MemoryOut.model_validate(row) for row in rows]
    logger.info("memories listed user=%s count=%d", user_id, len(memories))
    return memories


@router.post(
    "/memories/{memory_id}/confirm",
    response_model=MemoryOut,
    responses={409: {"description": "Withdrawn memory cannot be reconfirmed"}},
)
def confirm_memory(memory_id: str, payload: MemoryAction, request: Request) -> MemoryOut:
    try:
        row = _core(request).confirm_memory(memory_id, _user_id(payload.user_id))
    except (MemoryNotFound, MemoryStateConflict, UserMismatch) as exc:
        raise as_http_error(exc) from exc
    logger.info("memory confirmed memory=%s", row.memory_id)
    return MemoryOut.model_validate(row)


@router.post("/memories/{memory_id}/withdraw", response_model=MemoryOut)
def withdraw_memory(memory_id: str, payload: MemoryAction, request: Request) -> MemoryOut:
    try:
        row = _core(request).withdraw_memory(memory_id, _user_id(payload.user_id))
    except (MemoryNotFound, UserMismatch) as exc:
        raise as_http_error(exc) from exc
    logger.info("memory withdrawn memory=%s", row.memory_id)
    return MemoryOut.model_validate(row)
