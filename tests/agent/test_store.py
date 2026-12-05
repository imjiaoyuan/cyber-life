"""Store: migrations, repositories, FK actions, and FTS recall filters."""

import json
import threading

import pytest

from agent.store.migrations import apply_migrations
from agent.store.repos import MemoryRepo, SessionRepo, SummaryRepo, TurnRepo
from agent.store.schema import MemoryRow, SessionRow, Store, SummaryRow, TurnRow

PAST = "2020-01-01T00:00:00+00:00"
FUTURE = "2099-01-01T00:00:00+00:00"


def make_session(repo: SessionRepo, user: str = "u1", character: str = "su-shi") -> SessionRow:
    return repo.add(
        SessionRow(
            session_id="",
            character_id=character,
            character_version="1",
            user_id=user,
            created_at="",
        )
    )


def make_turn(repo: TurnRepo, session_id: str, text: str = "内容", role: str = "user") -> TurnRow:
    return repo.add(
        TurnRow(
            turn_id="",
            session_id=session_id,
            role=role,
            text=text,
            citation_ids="[]",
            prompt_tokens=None,
            completion_tokens=None,
            model=None,
            created_at="",
        )
    )


def make_memory(
    repo: MemoryRepo,
    user: str = "u1",
    character: str = "su-shi",
    content: str = "我最喜欢喝龙井茶",
    status: str = "confirmed",
    expires_at: str | None = None,
) -> MemoryRow:
    return repo.add(
        MemoryRow(
            memory_id="",
            user_id=user,
            character_id=character,
            scope="user",
            content=content,
            status=status,
            source_turn_id=None,
            created_at="",
            decided_at=None,
            expires_at=expires_at,
        )
    )


def test_store_serves_multiple_threads(store: Store) -> None:
    """Each thread gets its own connection; a write from another thread is visible."""
    sessions = SessionRepo(store)
    created: list[str] = []

    def worker() -> None:
        row = make_session(sessions, user="thread-user")
        created.append(row.session_id)

    thread = threading.Thread(target=worker)
    thread.start()
    thread.join()
    assert created
    assert sessions.get(created[0]) is not None


def test_migrations_are_idempotent(store: Store) -> None:
    versions = [row[0] for row in store.conn.execute("SELECT version FROM schema_migrations")]
    assert versions == [1]
    apply_migrations(store)  # second call is a no-op, not an error
    again = [row[0] for row in store.conn.execute("SELECT version FROM schema_migrations")]
    assert again == [1]


def test_session_round_trip_with_generated_ids(store: Store) -> None:
    sessions = SessionRepo(store)
    row = make_session(sessions)
    assert len(row.session_id) == 32
    assert row.created_at
    fetched = sessions.get(row.session_id)
    assert fetched == row
    assert sessions.get("missing") is None


def test_turn_requires_existing_session(store: Store) -> None:
    turns = TurnRepo(store)
    with pytest.raises(ValueError, match="missing session"):
        make_turn(turns, "no-such-session")


def test_turn_round_trip_and_count(store: Store) -> None:
    sessions = SessionRepo(store)
    turns = TurnRepo(store)
    session = make_session(sessions)
    t1 = make_turn(turns, session.session_id, "第一条")
    t2 = make_turn(turns, session.session_id, "第二条", role="assistant")
    assert turns.count(session.session_id) == 2
    listed = turns.list_for_session(session.session_id)
    assert [t.turn_id for t in listed] == [t1.turn_id, t2.turn_id]
    assert turns.get(t1.turn_id) == t1


def test_session_delete_cascades_turns_and_summaries(store: Store) -> None:
    sessions = SessionRepo(store)
    session = make_session(sessions)
    make_turn(TurnRepo(store), session.session_id)
    SummaryRepo(store).add(
        SummaryRow(
            summary_id="",
            session_id=session.session_id,
            covers_turn_ids=json.dumps(["t1"]),
            text="摘要",
            model="fake-model",
            created_at="",
        )
    )
    store.conn.execute("DELETE FROM sessions WHERE session_id = ?", (session.session_id,))
    store.conn.commit()
    assert store.conn.execute("SELECT COUNT(*) FROM turns").fetchone()[0] == 0
    assert store.conn.execute("SELECT COUNT(*) FROM summaries").fetchone()[0] == 0


def test_turn_delete_sets_memory_source_null(store: Store) -> None:
    sessions = SessionRepo(store)
    memories = MemoryRepo(store)
    session = make_session(sessions)
    turn = make_turn(TurnRepo(store), session.session_id)
    memory = make_memory(memories)
    store.conn.execute(
        "UPDATE memories SET source_turn_id = ? WHERE memory_id = ?",
        (turn.turn_id, memory.memory_id),
    )
    store.conn.commit()
    store.conn.execute("DELETE FROM turns WHERE turn_id = ?", (turn.turn_id,))
    store.conn.commit()
    assert memories.get(memory.memory_id) is not None
    assert memories.get(memory.memory_id).source_turn_id is None  # type: ignore[union-attr]


def test_unsummarized_excludes_covered_turns(store: Store) -> None:
    sessions = SessionRepo(store)
    turns = TurnRepo(store)
    summaries = SummaryRepo(store)
    session = make_session(sessions)
    added = [make_turn(turns, session.session_id, f"第{i}条") for i in range(4)]
    assert [t.turn_id for t in turns.unsummarized(session.session_id)] == [t.turn_id for t in added]
    summaries.add(
        SummaryRow(
            summary_id="",
            session_id=session.session_id,
            covers_turn_ids=json.dumps([t.turn_id for t in added[:2]]),
            text="摘要",
            model="fake-model",
            created_at="",
        )
    )
    assert [t.turn_id for t in turns.unsummarized(session.session_id)] == [
        t.turn_id for t in added[2:]
    ]


def test_memory_status_transitions(store: Store) -> None:
    memories = MemoryRepo(store)
    row = make_memory(memories, status="candidate")
    assert row.status == "candidate"
    updated = memories.set_status(row.memory_id, "confirmed", decided_at=FUTURE)
    assert updated is not None
    assert updated.status == "confirmed"
    assert updated.decided_at == FUTURE
    withdrawn = memories.set_status(row.memory_id, "withdrawn", decided_at=FUTURE)
    assert withdrawn is not None
    assert withdrawn.status == "withdrawn"


def test_recall_filters_status_owner_and_expiry(store: Store) -> None:
    memories = MemoryRepo(store)
    owned = make_memory(memories, content="我最喜欢喝龙井茶", status="confirmed")
    make_memory(memories, content="我也最喜欢喝龙井茶", status="candidate")
    make_memory(memories, user="u2", content="别人最喜欢喝龙井茶", status="confirmed")
    make_memory(memories, content="撤回的龙井茶记忆", status="withdrawn")
    make_memory(memories, content="过期的我最喜欢喝龙井茶", status="confirmed", expires_at=PAST)
    unexpired = make_memory(
        memories,
        content="去年我最喜欢喝龙井茶",
        status="confirmed",
        expires_at=FUTURE,
    )

    rows = memories.recall("u1", "su-shi", "我最喜欢喝龙井茶", cap=10)
    # Newest first; both matching rows contain the query as a contiguous substring.
    assert [r.memory_id for r in rows] == [unexpired.memory_id, owned.memory_id]


def test_recall_respects_cap(store: Store) -> None:
    memories = MemoryRepo(store)
    make_memory(memories, content="我最喜欢喝龙井茶")
    newest = make_memory(memories, content="其实我最喜欢喝龙井茶")
    rows = memories.recall("u1", "su-shi", "我最喜欢喝龙井茶", cap=1)
    assert [r.memory_id for r in rows] == [newest.memory_id]


def test_recall_short_query_legitimately_matches_nothing(store: Store) -> None:
    memories = MemoryRepo(store)
    make_memory(memories, content="我最喜欢喝龙井茶")
    assert memories.recall("u1", "su-shi", "茶", cap=5) == []


def test_summary_round_trip_and_latest(store: Store) -> None:
    sessions = SessionRepo(store)
    summaries = SummaryRepo(store)
    session = make_session(sessions)
    s1 = summaries.add(
        SummaryRow(
            summary_id="",
            session_id=session.session_id,
            covers_turn_ids=json.dumps(["a"]),
            text="第一份",
            model="fake-model",
            created_at="",
        )
    )
    summaries.add(
        SummaryRow(
            summary_id="",
            session_id=session.session_id,
            covers_turn_ids=json.dumps(["b"]),
            text="第二份",
            model="fake-model",
            created_at="",
        )
    )
    latest = summaries.latest_for_session(session.session_id)
    assert latest is not None
    assert latest.text == "第二份"
    assert latest.summary_id != s1.summary_id
    assert summaries.latest_for_session("no-session") is None


def test_summary_rejects_invalid_coverage_json(store: Store) -> None:
    sessions = SessionRepo(store)
    summaries = SummaryRepo(store)
    session = make_session(sessions)
    with pytest.raises(ValueError):
        summaries.add(
            SummaryRow(
                summary_id="",
                session_id=session.session_id,
                covers_turn_ids="not-json",
                text="摘要",
                model="fake-model",
                created_at="",
            )
        )
