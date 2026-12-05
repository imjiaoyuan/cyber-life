"""HTTP routes under ``/api/v1``.

Routes hold no agent internals: they talk to ``app.state.core`` (the facade), to the
typed read-only repositories for listings the facade does not expose, and to
``contracts.api`` schemas. SQL outside the repo modules is the one sanctioned
exception here (docs/http-seams.md): the facade has no session/turn/memory listing
method, so the memory listing query is read-only and built in this module.
"""

import json
from typing import Literal

from fastapi import APIRouter, Request

from agent import (
    AgentCore,
    CharacterMismatch,
    ContextBudgetError,
    MemoryNotFound,
    ModelError,
    OutputPolicyViolation,
    SessionNotFound,
    UserMismatch,
)
from agent.log import get_logger
from agent.store.repos import SessionRepo, TurnRepo
from agent.store.schema import MemoryRow, SessionRow, Store, TurnRow
from contracts.api import (
    ChatOut,
    ChatRequest,
    HealthOut,
    MemoryAction,
    MemoryOut,
    SessionCreate,
    SessionOut,
    TurnOut,
)
from contracts.release import CharacterManifest

from .errors import as_http_error, build_modern_material

__all__ = ["router"]

logger = get_logger(__name__)

router = APIRouter(prefix="/api/v1")

MemoryStatus = Literal["candidate", "confirmed", "withdrawn"]

_MEMORY_SELECT = (
    "SELECT memory_id, user_id, character_id, scope, content, status,"
    " source_turn_id, created_at, decided_at, expires_at FROM memories"
)


def _core(request: Request) -> AgentCore:
    core: AgentCore = request.app.state.core
    return core


def _store(request: Request) -> Store:
    store: Store = request.app.state.store
    return store


def _manifest(request: Request) -> CharacterManifest:
    manifest: CharacterManifest = request.app.state.manifest
    return manifest


def _owned_session(store: Store, session_id: str, user_id: str) -> SessionRow:
    row = SessionRepo(store).get(session_id)
    if row is None:
        raise as_http_error(SessionNotFound(f"session not found: {session_id}"))
    if row.user_id != user_id:
        raise as_http_error(UserMismatch(f"user {user_id} does not own session {session_id}"))
    return row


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


def _memory_row(row: tuple[object, ...]) -> MemoryRow:
    return MemoryRow(
        memory_id=str(row[0]),
        user_id=str(row[1]),
        character_id=str(row[2]),
        scope=str(row[3]),
        content=str(row[4]),
        status=str(row[5]),
        source_turn_id=None if row[6] is None else str(row[6]),
        created_at=str(row[7]),
        decided_at=None if row[8] is None else str(row[8]),
        expires_at=None if row[9] is None else str(row[9]),
    )


@router.get("/health", response_model=HealthOut)
def health(request: Request) -> HealthOut:
    manifest = _manifest(request)
    return HealthOut(
        status="ok",
        character_id=manifest.character_id,
        persona_version=manifest.persona_version,
    )


@router.post("/sessions", response_model=SessionOut, status_code=201)
def create_session(payload: SessionCreate, request: Request) -> SessionOut:
    row = _core(request).create_session(payload.user_id)
    logger.info("session created session=%s", row.session_id)
    return SessionOut.model_validate(row)


@router.get("/sessions/{session_id}", response_model=SessionOut)
def get_session(session_id: str, user_id: str, request: Request) -> SessionOut:
    return SessionOut.model_validate(_owned_session(_store(request), session_id, user_id))


@router.get("/sessions/{session_id}/turns", response_model=list[TurnOut])
def list_turns(session_id: str, user_id: str, request: Request) -> list[TurnOut]:
    store = _store(request)
    _owned_session(store, session_id, user_id)
    rows = TurnRepo(store).list_for_session(session_id)
    logger.info("turns listed session=%s count=%d", session_id, len(rows))
    return [_turn_out(row) for row in rows]


@router.post("/sessions/{session_id}/chat", response_model=ChatOut)
def chat(session_id: str, payload: ChatRequest, request: Request) -> ChatOut:
    material = build_modern_material(payload.modern_material)
    try:
        result = _core(request).chat(
            session_id, payload.user_id, payload.text, modern_material=material
        )
    except (
        SessionNotFound,
        UserMismatch,
        CharacterMismatch,
        OutputPolicyViolation,
        ContextBudgetError,
        ModelError,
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
    query = _MEMORY_SELECT + " WHERE user_id = ?"
    params: list[str] = [user_id]
    if status is not None:
        query += " AND status = ?"
        params.append(status)
    if character_id is not None:
        query += " AND character_id = ?"
        params.append(character_id)
    query += " ORDER BY created_at, rowid"
    rows = _store(request).conn.execute(query, params).fetchall()
    memories = [MemoryOut.model_validate(_memory_row(row)) for row in rows]
    logger.info("memories listed user=%s count=%d", user_id, len(memories))
    return memories


@router.post("/memories/{memory_id}/confirm", response_model=MemoryOut)
def confirm_memory(memory_id: str, payload: MemoryAction, request: Request) -> MemoryOut:
    try:
        row = _core(request).confirm_memory(memory_id, payload.user_id)
    except (MemoryNotFound, UserMismatch) as exc:
        raise as_http_error(exc) from exc
    logger.info("memory confirmed memory=%s", row.memory_id)
    return MemoryOut.model_validate(row)


@router.post("/memories/{memory_id}/withdraw", response_model=MemoryOut)
def withdraw_memory(memory_id: str, payload: MemoryAction, request: Request) -> MemoryOut:
    try:
        row = _core(request).withdraw_memory(memory_id, payload.user_id)
    except (MemoryNotFound, UserMismatch) as exc:
        raise as_http_error(exc) from exc
    logger.info("memory withdrawn memory=%s", row.memory_id)
    return MemoryOut.model_validate(row)
