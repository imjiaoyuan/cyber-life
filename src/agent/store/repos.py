"""Typed repositories: the only place SQL is written, and the only place rows
meet tuples.

Every ``add`` generates the id and created_at when the caller leaves them empty and
returns the fully populated stored row — callers never fabricate ids themselves.
"""

import json
import sqlite3
from uuid import uuid4

from .schema import MemoryRow, SessionRow, Store, SummaryRow, TurnRow, utc_now_iso

__all__ = ["MemoryRepo", "SessionRepo", "SummaryRepo", "TurnRepo"]


def _new_id() -> str:
    return uuid4().hex


class SessionRepo:
    def __init__(self, store: Store) -> None:
        self._store = store

    def add(self, row: SessionRow) -> SessionRow:
        session_id = row.session_id or _new_id()
        created_at = row.created_at or utc_now_iso()
        self._store.conn.execute(
            "INSERT INTO sessions"
            " (session_id, character_id, character_version, user_id, created_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (session_id, row.character_id, row.character_version, row.user_id, created_at),
        )
        self._store.conn.commit()
        return SessionRow(
            session_id=session_id,
            character_id=row.character_id,
            character_version=row.character_version,
            user_id=row.user_id,
            created_at=created_at,
        )

    def get(self, session_id: str) -> SessionRow | None:
        row = self._store.conn.execute(
            "SELECT session_id, character_id, character_version, user_id, created_at"
            " FROM sessions WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        if row is None:
            return None
        return SessionRow(
            session_id=row[0],
            character_id=row[1],
            character_version=row[2],
            user_id=row[3],
            created_at=row[4],
        )


class TurnRepo:
    def __init__(self, store: Store) -> None:
        self._store = store

    def add(self, row: TurnRow) -> TurnRow:
        turn_id = row.turn_id or _new_id()
        created_at = row.created_at or utc_now_iso()
        try:
            self._store.conn.execute(
                "INSERT INTO turns (turn_id, session_id, role, text, citation_ids,"
                " prompt_tokens, completion_tokens, model, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    turn_id,
                    row.session_id,
                    row.role,
                    row.text,
                    row.citation_ids,
                    row.prompt_tokens,
                    row.completion_tokens,
                    row.model,
                    created_at,
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise ValueError(f"turn references a missing session {row.session_id}") from exc
        self._store.conn.commit()
        return TurnRow(
            turn_id=turn_id,
            session_id=row.session_id,
            role=row.role,
            text=row.text,
            citation_ids=row.citation_ids,
            prompt_tokens=row.prompt_tokens,
            completion_tokens=row.completion_tokens,
            model=row.model,
            created_at=created_at,
        )

    def get(self, turn_id: str) -> TurnRow | None:
        rows = self._list("WHERE turn_id = ?", (turn_id,))
        return rows[0] if rows else None

    def list_for_session(self, session_id: str) -> list[TurnRow]:
        return self._list("WHERE session_id = ? ORDER BY created_at, rowid", (session_id,))

    def count(self, session_id: str) -> int:
        row = self._store.conn.execute(
            "SELECT COUNT(*) FROM turns WHERE session_id = ?", (session_id,)
        ).fetchone()
        return int(row[0])

    def unsummarized(self, session_id: str) -> list[TurnRow]:
        """Turns not covered by any summary of this session, oldest first."""
        return self._list(
            "WHERE session_id = ? AND turn_id NOT IN ("
            "  SELECT je.value FROM summaries s, json_each(s.covers_turn_ids) je"
            "  WHERE s.session_id = ?)"
            " ORDER BY created_at, rowid",
            (session_id, session_id),
        )

    def _list(self, clause: str, params: tuple[str, ...]) -> list[TurnRow]:
        rows = self._store.conn.execute(
            "SELECT turn_id, session_id, role, text, citation_ids, prompt_tokens,"
            f" completion_tokens, model, created_at FROM turns {clause}",
            params,
        ).fetchall()
        return [
            TurnRow(
                turn_id=r[0],
                session_id=r[1],
                role=r[2],
                text=r[3],
                citation_ids=r[4],
                prompt_tokens=r[5],
                completion_tokens=r[6],
                model=r[7],
                created_at=r[8],
            )
            for r in rows
        ]


class MemoryRepo:
    def __init__(self, store: Store) -> None:
        self._store = store

    def add(self, row: MemoryRow) -> MemoryRow:
        memory_id = row.memory_id or _new_id()
        created_at = row.created_at or utc_now_iso()
        try:
            self._store.conn.execute(
                "INSERT INTO memories (memory_id, user_id, character_id, scope, content,"
                " status, source_turn_id, created_at, decided_at, expires_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    memory_id,
                    row.user_id,
                    row.character_id,
                    row.scope,
                    row.content,
                    row.status,
                    row.source_turn_id,
                    created_at,
                    row.decided_at,
                    row.expires_at,
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise ValueError(f"memory references a missing turn {row.source_turn_id}") from exc
        self._store.conn.commit()
        return MemoryRow(
            memory_id=memory_id,
            user_id=row.user_id,
            character_id=row.character_id,
            scope=row.scope,
            content=row.content,
            status=row.status,
            source_turn_id=row.source_turn_id,
            created_at=created_at,
            decided_at=row.decided_at,
            expires_at=row.expires_at,
        )

    def get(self, memory_id: str) -> MemoryRow | None:
        row = self._store.conn.execute(
            "SELECT memory_id, user_id, character_id, scope, content, status,"
            " source_turn_id, created_at, decided_at, expires_at"
            " FROM memories WHERE memory_id = ?",
            (memory_id,),
        ).fetchone()
        if row is None:
            return None
        return self._row(row)

    def set_status(self, memory_id: str, status: str, *, decided_at: str) -> MemoryRow | None:
        self._store.conn.execute(
            "UPDATE memories SET status = ?, decided_at = ? WHERE memory_id = ?",
            (status, decided_at, memory_id),
        )
        self._store.conn.commit()
        return self.get(memory_id)

    def recall(self, user_id: str, character_id: str, query: str, *, cap: int) -> list[MemoryRow]:
        """Confirmed, unexpired memories matching the FTS query, newest first.

        The query is wrapped as an FTS5 phrase so user text can never inject query
        operators. Trigram needs at least 3 characters; a short query legitimately
        matches nothing (documented, not an error).
        """
        phrase = '"' + query.replace('"', '""') + '"'
        rows = self._store.conn.execute(
            "SELECT m.memory_id, m.user_id, m.character_id, m.scope, m.content, m.status,"
            " m.source_turn_id, m.created_at, m.decided_at, m.expires_at"
            " FROM memory_fts f JOIN memories m ON m.rowid = f.rowid"
            " WHERE memory_fts MATCH ? AND m.user_id = ? AND m.character_id = ?"
            " AND m.status = 'confirmed' AND (m.expires_at IS NULL OR m.expires_at > ?)"
            " ORDER BY m.created_at DESC, m.rowid DESC LIMIT ?",
            (phrase, user_id, character_id, utc_now_iso(), cap),
        ).fetchall()
        return [self._row(r) for r in rows]

    def _row(self, r: tuple[object, ...]) -> MemoryRow:
        return MemoryRow(
            memory_id=str(r[0]),
            user_id=str(r[1]),
            character_id=str(r[2]),
            scope=str(r[3]),
            content=str(r[4]),
            status=str(r[5]),
            source_turn_id=r[6] if r[6] is None else str(r[6]),
            created_at=str(r[7]),
            decided_at=r[8] if r[8] is None else str(r[8]),
            expires_at=r[9] if r[9] is None else str(r[9]),
        )


class SummaryRepo:
    def __init__(self, store: Store) -> None:
        self._store = store

    def add(self, row: SummaryRow) -> SummaryRow:
        summary_id = row.summary_id or _new_id()
        created_at = row.created_at or utc_now_iso()
        json.loads(row.covers_turn_ids)  # fail fast on a non-JSON payload
        try:
            self._store.conn.execute(
                "INSERT INTO summaries (summary_id, session_id, covers_turn_ids, text,"
                " model, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (summary_id, row.session_id, row.covers_turn_ids, row.text, row.model, created_at),
            )
        except sqlite3.IntegrityError as exc:
            raise ValueError(f"summary references a missing session {row.session_id}") from exc
        self._store.conn.commit()
        return SummaryRow(
            summary_id=summary_id,
            session_id=row.session_id,
            covers_turn_ids=row.covers_turn_ids,
            text=row.text,
            model=row.model,
            created_at=created_at,
        )

    def latest_for_session(self, session_id: str) -> SummaryRow | None:
        row = self._store.conn.execute(
            "SELECT summary_id, session_id, covers_turn_ids, text, model, created_at"
            " FROM summaries WHERE session_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 1",
            (session_id,),
        ).fetchone()
        if row is None:
            return None
        return SummaryRow(
            summary_id=row[0],
            session_id=row[1],
            covers_turn_ids=row[2],
            text=row[3],
            model=row[4],
            created_at=row[5],
        )
