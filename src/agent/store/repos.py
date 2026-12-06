"""Typed repositories: the only place SQL is written, and the only place rows
meet tuples.

Every ``add`` generates the id and created_at when the caller leaves them empty and
returns the fully populated stored row — callers never fabricate ids themselves.

Stored timestamps are ISO-8601 strings whose precision and offset vary by writer, so
every ordering and every withdrawal-cutoff decision parses them into aware datetimes
first (``parse_instant``) rather than comparing the raw strings.
"""

import json
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4

from .schema import MemoryRow, SessionRow, Store, SummaryRow, TopicRow, TurnRow, utc_now_iso

__all__ = [
    "MemoryRepo",
    "SessionRepo",
    "SummaryRepo",
    "TopicRepo",
    "TurnRepo",
    "parse_instant",
]

_TURN_COLUMNS = (
    "t.turn_id, t.session_id, t.role, t.text, t.citation_ids, t.prompt_tokens,"
    " t.completion_tokens, t.model, t.created_at"
)
_SUMMARY_COLUMNS = "s.summary_id, s.session_id, s.covers_turn_ids, s.text, s.model, s.created_at"
_MEMORY_COLUMNS = (
    "m.memory_id, m.user_id, m.character_id, m.scope, m.content, m.status,"
    " m.source_turn_id, m.created_at, m.decided_at, m.expires_at"
)


def _new_id() -> str:
    return uuid4().hex


def parse_instant(value: str) -> datetime:
    """Parse a stored timestamp into an aware UTC datetime.

    A malformed or naive timestamp is a corrupt record, never a defaulted one: it
    raises instead of being silently read as "now" or as equal to anything.
    """
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"stored timestamp is not ISO-8601: {value!r}") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"stored timestamp must be timezone-aware: {value!r}")
    return parsed.astimezone(UTC)


def _parse_optional(value: object) -> datetime | None:
    return None if value is None else parse_instant(str(value))


@dataclass(frozen=True)
class _SummaryTrust:
    """Which summaries of one session are still reinjectable and what they cover.

    A summary turns ``invalid`` as soon as it covers a turn the withdrawal cutoff
    disqualified, or a turn id that no longer resolves. ``covered`` holds the turn
    ids of the summaries that are still trustworthy — only those may stay out of the
    raw window, so an invalidated summary never swallows its eligible turns.
    """

    invalid: frozenset[str]
    covered: frozenset[str]


def _summary_trust(
    conn: sqlite3.Connection, session_id: str, cutoff: datetime | None
) -> _SummaryTrust:
    rows = conn.execute(
        "SELECT s.summary_id, t.turn_id, t.created_at"
        " FROM summaries s"
        " JOIN json_each(s.covers_turn_ids) je"
        " LEFT JOIN turns t ON t.turn_id = je.value AND t.session_id = s.session_id"
        " WHERE s.session_id = ?",
        (session_id,),
    ).fetchall()
    invalid: set[str] = set()
    covered: dict[str, list[str]] = {}
    for summary_id, turn_id, created_at in rows:
        if turn_id is None or (cutoff is not None and parse_instant(str(created_at)) < cutoff):
            invalid.add(str(summary_id))
        else:
            covered.setdefault(str(summary_id), []).append(str(turn_id))
    return _SummaryTrust(
        invalid=frozenset(invalid),
        covered=frozenset(
            turn_id
            for summary_id, turn_ids in covered.items()
            if summary_id not in invalid
            for turn_id in turn_ids
        ),
    )


def _insert_topic(
    conn: sqlite3.Connection, row: TopicRow, session_id: str, created_at: str
) -> None:
    conn.execute(
        "INSERT INTO session_topics"
        " (session_id, title, url, content_type, author, retrieved_at, text,"
        " authorized, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            session_id,
            row.title,
            row.url,
            row.content_type,
            row.author,
            row.retrieved_at,
            row.text,
            int(row.authorized),
            created_at,
        ),
    )


class SessionRepo:
    def __init__(self, store: Store) -> None:
        self._store = store

    def add(self, row: SessionRow) -> SessionRow:
        session, _ = self.add_with_topic(row, None)
        return session

    def add_with_topic(
        self, row: SessionRow, topic: TopicRow | None
    ) -> tuple[SessionRow, TopicRow | None]:
        """Insert a session and its optional topic snapshot in one transaction."""
        session_id = row.session_id or _new_id()
        created_at = row.created_at or utc_now_iso()
        topic_created_at = topic.created_at or utc_now_iso() if topic is not None else ""
        conn = self._store.conn
        try:
            conn.execute(
                "INSERT INTO sessions"
                " (session_id, character_id, character_version, user_id, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (session_id, row.character_id, row.character_version, row.user_id, created_at),
            )
            stored_topic = None
            if topic is not None:
                stored_topic = TopicRow(
                    session_id=session_id,
                    title=topic.title,
                    url=topic.url,
                    content_type=topic.content_type,
                    author=topic.author,
                    retrieved_at=topic.retrieved_at,
                    text=topic.text,
                    authorized=topic.authorized,
                    created_at=topic_created_at,
                )
                _insert_topic(conn, stored_topic, session_id, topic_created_at)
            conn.commit()
        except sqlite3.IntegrityError as exc:
            conn.rollback()
            raise ValueError("session or topic violated a storage constraint") from exc
        return (
            SessionRow(
                session_id=session_id,
                character_id=row.character_id,
                character_version=row.character_version,
                user_id=row.user_id,
                created_at=created_at,
            ),
            stored_topic,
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


class TopicRepo:
    def __init__(self, store: Store) -> None:
        self._store = store

    def add(self, row: TopicRow) -> TopicRow:
        """Insert an immutable topic snapshot for an existing session."""
        if not row.session_id:
            raise ValueError("topic requires a session id")
        created_at = row.created_at or utc_now_iso()
        try:
            _insert_topic(self._store.conn, row, row.session_id, created_at)
        except sqlite3.IntegrityError as exc:
            self._store.conn.rollback()
            raise ValueError("topic violated a storage constraint") from exc
        self._store.conn.commit()
        return TopicRow(
            session_id=row.session_id,
            title=row.title,
            url=row.url,
            content_type=row.content_type,
            author=row.author,
            retrieved_at=row.retrieved_at,
            text=row.text,
            authorized=row.authorized,
            created_at=created_at,
        )

    def get(self, session_id: str) -> TopicRow | None:
        row = self._store.conn.execute(
            "SELECT session_id, title, url, content_type, author, retrieved_at, text,"
            " authorized, created_at FROM session_topics WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        if row is None:
            return None
        return TopicRow(
            session_id=row[0],
            title=row[1],
            url=row[2],
            content_type=row[3],
            author=row[4],
            retrieved_at=row[5],
            text=row[6],
            authorized=bool(row[7]),
            created_at=row[8],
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
        rows = self._list("WHERE t.turn_id = ?", (turn_id,))
        return rows[0] if rows else None

    def list_for_session(self, session_id: str) -> list[TurnRow]:
        """Every turn of this session, oldest first, ordered by real time then rowid."""
        return self._list("WHERE t.session_id = ?", (session_id,))

    def count(self, session_id: str) -> int:
        row = self._store.conn.execute(
            "SELECT COUNT(*) FROM turns WHERE session_id = ?", (session_id,)
        ).fetchone()
        return int(row[0])

    def unsummarized(self, session_id: str, *, cutoff: datetime | None = None) -> list[TurnRow]:
        """Turns still available as raw context, oldest first.

        A turn is raw when no trustworthy summary covers it; a summary covering a
        disqualified turn is distrusted, so its eligible turns return here. With a
        ``cutoff`` (this user–character withdrawal instant), turns created before it
        never appear — they belong to interaction the user withdrew and must not
        re-enter any prompt, including a future summary.
        """
        trust = _summary_trust(self._store.conn, session_id, cutoff)
        return [
            turn
            for turn in self.list_for_session(session_id)
            if turn.turn_id not in trust.covered
            and (cutoff is None or parse_instant(turn.created_at) >= cutoff)
        ]

    def _list(self, clause: str, params: tuple[object, ...]) -> list[TurnRow]:
        rows = self._store.conn.execute(
            f"SELECT t.rowid, {_TURN_COLUMNS} FROM turns t {clause}", params
        ).fetchall()
        # Ordering happens after parsing: ISO strings with different precision or
        # offset do not sort chronologically as text.
        ordered = sorted(rows, key=lambda r: (parse_instant(str(r[9])), int(r[0])))
        return [
            TurnRow(
                turn_id=r[1],
                session_id=r[2],
                role=r[3],
                text=r[4],
                citation_ids=r[5],
                prompt_tokens=r[6],
                completion_tokens=r[7],
                model=r[8],
                created_at=r[9],
            )
            for r in ordered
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
            f"SELECT {_MEMORY_COLUMNS} FROM memories m WHERE m.memory_id = ?",
            (memory_id,),
        ).fetchone()
        if row is None:
            return None
        return self._row(row)

    def withdrawal_cutoff(self, user_id: str, character_id: str) -> datetime | None:
        """Latest withdrawal instant for one user–character pair, or None when none.

        Only genuinely withdrawn rows count, and the maximum is taken over parsed
        datetimes. A withdrawn row without a decision time cannot be dated, and
        guessing (from ``created_at`` or from skipping the row) would move the
        cutoff earlier and re-admit history the user withdrew — so it raises and
        fails closed instead.
        """
        rows = self._store.conn.execute(
            "SELECT decided_at FROM memories"
            " WHERE user_id = ? AND character_id = ? AND status = 'withdrawn'",
            (user_id, character_id),
        ).fetchall()
        instants: list[datetime] = []
        for (decided_at,) in rows:
            if decided_at is None:
                raise ValueError(
                    f"withdrawn memory for user {user_id} / character {character_id}"
                    " has no decided_at; the history cutoff cannot be determined"
                )
            instants.append(parse_instant(str(decided_at)))
        return max(instants) if instants else None

    def set_status(self, memory_id: str, status: str, *, decided_at: str) -> MemoryRow | None:
        """Apply a decision, except to a withdrawn record.

        ``withdrawn`` is terminal: the ``status != 'withdrawn'`` guard makes this a
        no-op for an already-withdrawn row, so a confirmation racing a withdrawal
        can never overwrite it and move the history cutoff back. The stored row is
        returned as it actually is now (None when the id is unknown), letting the
        caller compare requested and achieved state instead of assuming success.
        """
        self._store.conn.execute(
            "UPDATE memories SET status = ?, decided_at = ?"
            " WHERE memory_id = ? AND status != 'withdrawn'",
            (status, decided_at, memory_id),
        )
        self._store.conn.commit()
        return self.get(memory_id)

    def list_for_user(
        self,
        user_id: str,
        *,
        status: str | None = None,
        character_id: str | None = None,
    ) -> list[MemoryRow]:
        """All memory rows owned by a user, oldest first; optional exact filters."""
        query = f"SELECT {_MEMORY_COLUMNS} FROM memories m WHERE m.user_id = ?"
        params: list[str] = [user_id]
        if status is not None:
            query += " AND m.status = ?"
            params.append(status)
        if character_id is not None:
            query += " AND m.character_id = ?"
            params.append(character_id)
        query += " ORDER BY m.created_at, m.rowid"
        rows = self._store.conn.execute(query, params).fetchall()
        return [self._row(row) for row in rows]

    def recall(
        self,
        user_id: str,
        character_id: str,
        query: str,
        *,
        cap: int,
        cutoff: datetime | None = None,
    ) -> list[MemoryRow]:
        """Confirmed, unexpired memories matching the FTS query, newest first.

        The query is wrapped as an FTS5 phrase so user text can never inject query
        operators. Trigram needs at least 3 characters; a short query legitimately
        matches nothing (documented, not an error).

        ``cutoff`` is this user–character withdrawal instant; leaving it None asks
        the repo to look it up so no caller can recall around a withdrawal. A
        withdrawn statement can survive as an older confirmed memory, so nothing
        from before the cutoff is recalled: the memory itself must postdate it and,
        when it has a source turn, so must that turn. A record without a source turn
        is therefore only recallable when the record itself is newer than the cutoff.
        Filtering runs here in Python because the comparison needs real datetimes,
        not string order.
        """
        if cap <= 0:
            raise ValueError(f"recall cap must be positive, got {cap}")
        if cutoff is None:
            cutoff = self.withdrawal_cutoff(user_id, character_id)
        phrase = '"' + query.replace('"', '""') + '"'
        now = parse_instant(utc_now_iso())
        rows = self._store.conn.execute(
            f"SELECT m.rowid, {_MEMORY_COLUMNS}, t.created_at"
            " FROM memory_fts f JOIN memories m ON m.rowid = f.rowid"
            " LEFT JOIN turns t ON t.turn_id = m.source_turn_id"
            " WHERE memory_fts MATCH ? AND m.user_id = ? AND m.character_id = ?"
            " AND m.status = 'confirmed'",
            (phrase, user_id, character_id),
        ).fetchall()
        eligible: list[tuple[datetime, int, MemoryRow]] = []
        for row in rows:
            memory = self._row(row[1:])
            if memory.expires_at is not None and parse_instant(memory.expires_at) <= now:
                continue
            created = parse_instant(memory.created_at)
            if cutoff is not None:
                if created < cutoff:
                    continue
                source_created = _parse_optional(row[11])
                if source_created is not None and source_created < cutoff:
                    continue
            eligible.append((created, int(row[0]), memory))
        eligible.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return [memory for _, _, memory in eligible[:cap]]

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
        if not json.loads(row.covers_turn_ids):
            # An empty coverage set would read as a summary of nothing while quietly
            # hiding that no eligible turn was ever passed in.
            raise ValueError("summary must cover at least one turn")
        summary_id = row.summary_id or _new_id()
        created_at = row.created_at or utc_now_iso()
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

    def list_for_session(
        self, session_id: str, *, cutoff: datetime | None = None
    ) -> list[SummaryRow]:
        """Summaries still safe to reinject, oldest first, ordered by time then rowid.

        Summaries are written in non-cumulative batches, so each covers a distinct
        stretch of the conversation and the prompt needs every one of them, not just
        the newest. A summary covering any turn disqualified by ``cutoff`` is dropped
        as a whole and never used for generation; its still-eligible covered turns
        return to the raw window (see ``TurnRepo.unsummarized``).
        """
        invalid = _summary_trust(self._store.conn, session_id, cutoff).invalid
        rows = self._store.conn.execute(
            f"SELECT s.rowid, {_SUMMARY_COLUMNS} FROM summaries s WHERE s.session_id = ?",
            (session_id,),
        ).fetchall()
        ordered = sorted(
            (row for row in rows if str(row[1]) not in invalid),
            key=lambda r: (parse_instant(str(r[6])), int(r[0])),
        )
        return [
            SummaryRow(
                summary_id=row[1],
                session_id=row[2],
                covers_turn_ids=row[3],
                text=row[4],
                model=row[5],
                created_at=row[6],
            )
            for row in ordered
        ]

    def latest_for_session(self, session_id: str) -> SummaryRow | None:
        rows = self.list_for_session(session_id)
        return rows[-1] if rows else None
