"""Store: migrations, repositories, FK actions, FTS recall filters, and cutoffs."""

import json
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path

import pytest

import agent.store.migrations as migration_module
from agent.store.migrations import MigrationError, apply_migrations
from agent.store.repos import MemoryRepo, SessionRepo, SummaryRepo, TopicRepo, TurnRepo
from agent.store.schema import MemoryRow, SessionRow, Store, SummaryRow, TopicRow, TurnRow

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


def make_turn(
    repo: TurnRepo, session_id: str, text: str = "内容", role: str = "user", created_at: str = ""
) -> TurnRow:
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
            created_at=created_at,
        )
    )


def make_memory(
    repo: MemoryRepo,
    user: str = "u1",
    character: str = "su-shi",
    content: str = "我最喜欢喝龙井茶",
    status: str = "confirmed",
    expires_at: str | None = None,
    source_turn_id: str | None = None,
    created_at: str = "",
    decided_at: str | None = None,
) -> MemoryRow:
    return repo.add(
        MemoryRow(
            memory_id="",
            user_id=user,
            character_id=character,
            scope="user",
            content=content,
            status=status,
            source_turn_id=source_turn_id,
            created_at=created_at,
            decided_at=decided_at,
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
    assert versions == [1, 2]
    apply_migrations(store)  # second call is a no-op, not an error
    again = [row[0] for row in store.conn.execute("SELECT version FROM schema_migrations")]
    assert again == [1, 2]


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


def test_set_status_never_rewrites_a_withdrawn_record(store: Store) -> None:
    memories = MemoryRepo(store)
    row = make_memory(memories, status="candidate")
    withdrawn = memories.set_status(row.memory_id, "withdrawn", decided_at=PAST)
    assert withdrawn is not None

    # A confirmation racing the withdrawal must not overwrite it: status and
    # decided_at are frozen, so the history cutoff can never move backwards.
    after = memories.set_status(row.memory_id, "confirmed", decided_at=FUTURE)
    assert after == withdrawn
    assert memories.get(row.memory_id) == withdrawn


def test_withdrawal_cutoff_takes_the_latest_decision_and_is_scoped(store: Store) -> None:
    memories = MemoryRepo(store)
    assert memories.withdrawal_cutoff("u1", "su-shi") is None

    first = make_memory(memories, status="candidate")
    memories.set_status(first.memory_id, "withdrawn", decided_at="2026-01-01T00:00:00+00:00")
    assert memories.withdrawal_cutoff("u1", "su-shi") == datetime(2026, 1, 1, tzinfo=UTC)

    second = make_memory(memories, status="candidate")
    memories.set_status(second.memory_id, "withdrawn", decided_at="2026-03-01T01:00:00+01:00")
    # 2026-03-01T01:00+01:00 is 2026-03-01T00:00Z, later than the first decision.
    assert memories.withdrawal_cutoff("u1", "su-shi") == datetime(2026, 3, 1, tzinfo=UTC)
    assert memories.withdrawal_cutoff("u2", "su-shi") is None
    assert memories.withdrawal_cutoff("u1", "other-char") is None


def test_withdrawal_cutoff_fails_closed_without_a_decision_time(store: Store) -> None:
    memories = MemoryRepo(store)
    make_memory(memories, status="withdrawn", decided_at=None)
    with pytest.raises(ValueError, match="decided_at"):
        memories.withdrawal_cutoff("u1", "su-shi")
    # Recall looks the cutoff up itself, so it cannot silently skip the withdrawal.
    with pytest.raises(ValueError, match="decided_at"):
        memories.recall("u1", "su-shi", "我最喜欢喝龙井茶", cap=5)


def test_recall_excludes_records_from_before_the_cutoff(store: Store) -> None:
    sessions = SessionRepo(store)
    turns = TurnRepo(store)
    memories = MemoryRepo(store)
    session = make_session(sessions)
    old_turn = make_turn(
        turns, session.session_id, "旧来源", created_at="2026-01-01T00:00:00+00:00"
    )
    new_turn = make_turn(
        turns, session.session_id, "新来源", created_at="2026-03-01T00:00:00+00:00"
    )
    old = make_memory(
        memories,
        content="我最喜欢喝龙井茶",
        source_turn_id=old_turn.turn_id,
        created_at="2026-01-02T00:00:00+00:00",
    )
    free_old = make_memory(
        memories, content="过去喜欢喝龙井茶", created_at="2026-01-02T00:00:00+00:00"
    )
    new = make_memory(
        memories,
        content="现在也喜欢喝龙井茶",
        source_turn_id=new_turn.turn_id,
        created_at="2026-03-02T00:00:00+00:00",
    )
    free_new = make_memory(
        memories, content="以后还是喝龙井茶", created_at="2026-03-02T00:00:00+00:00"
    )

    everything = memories.recall("u1", "su-shi", "龙井茶", cap=10)
    assert [row.memory_id for row in everything] == [
        free_new.memory_id,
        new.memory_id,
        free_old.memory_id,
        old.memory_id,
    ]

    cutoff = datetime(2026, 2, 1, tzinfo=UTC)
    kept = memories.recall("u1", "su-shi", "龙井茶", cap=10, cutoff=cutoff)
    # Both older records are out: one by its own creation time, one by its source
    # turn; a record without a source turn is only recallable when it is newer.
    assert [row.memory_id for row in kept] == [free_new.memory_id, new.memory_id]


def test_recall_filters_status_owner_and_expiry(store: Store) -> None:
    memories = MemoryRepo(store)
    owned = make_memory(memories, content="我最喜欢喝龙井茶", status="confirmed")
    make_memory(memories, content="我也最喜欢喝龙井茶", status="candidate")
    make_memory(memories, user="u2", content="别人最喜欢喝龙井茶", status="confirmed")
    make_memory(memories, content="撤回的龙井茶记忆", status="withdrawn", decided_at=PAST)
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


def test_turn_ordering_uses_real_times_not_text(store: Store) -> None:
    session = make_session(SessionRepo(store))
    turns = TurnRepo(store)
    # 00:30+01:00 is 23:30Z, earlier than 00:00Z the same day, yet sorts later as text.
    earlier = make_turn(turns, session.session_id, "先发生", created_at="2026-01-01T00:30:00+01:00")
    later = make_turn(turns, session.session_id, "后发生", created_at="2026-01-01T00:00:00+00:00")
    assert [t.turn_id for t in turns.list_for_session(session.session_id)] == [
        earlier.turn_id,
        later.turn_id,
    ]


def test_unsummarized_cutoff_compares_datetimes_not_strings(store: Store) -> None:
    session = make_session(SessionRepo(store))
    turns = TurnRepo(store)
    before = make_turn(turns, session.session_id, "撤回前", created_at="2026-01-31T23:00:00+02:00")
    after = make_turn(turns, session.session_id, "撤回后", created_at="2026-02-01T01:00:00+00:00")
    assert [t.turn_id for t in turns.unsummarized(session.session_id)] == [
        before.turn_id,
        after.turn_id,
    ]
    # 23:00+02:00 is 21:00Z, before this cutoff; a text comparison would keep it.
    cutoff = datetime(2026, 1, 31, 22, 0, tzinfo=UTC)
    assert [t.turn_id for t in turns.unsummarized(session.session_id, cutoff=cutoff)] == [
        after.turn_id
    ]


def test_summary_covering_a_disqualified_turn_is_dropped_and_its_turns_return(
    store: Store,
) -> None:
    sessions = SessionRepo(store)
    turns = TurnRepo(store)
    summaries = SummaryRepo(store)
    session = make_session(sessions)
    old = make_turn(turns, session.session_id, "撤回前", created_at="2026-01-01T00:00:00+00:00")
    fresh = make_turn(turns, session.session_id, "撤回后", created_at="2026-03-01T00:00:00+00:00")
    summary = summaries.add(
        SummaryRow(
            summary_id="",
            session_id=session.session_id,
            covers_turn_ids=json.dumps([old.turn_id, fresh.turn_id]),
            text="跨批摘要",
            model="fake-model",
            created_at="2026-03-02T00:00:00+00:00",
        )
    )
    assert [row.summary_id for row in summaries.list_for_session(session.session_id)] == [
        summary.summary_id
    ]
    assert turns.unsummarized(session.session_id) == []

    cutoff = datetime(2026, 2, 1, tzinfo=UTC)
    # The summary covers a withdrawn turn, so it can never be reinjected; the turn
    # that is still eligible must come back as raw context instead of being lost.
    assert summaries.list_for_session(session.session_id, cutoff=cutoff) == []
    assert [t.turn_id for t in turns.unsummarized(session.session_id, cutoff=cutoff)] == [
        fresh.turn_id
    ]


def test_summary_ordering_uses_real_times_not_text(store: Store) -> None:
    sessions = SessionRepo(store)
    turns = TurnRepo(store)
    summaries = SummaryRepo(store)
    session = make_session(sessions)
    later = make_turn(turns, session.session_id, "甲", created_at="2026-01-01T00:00:00+00:00")
    earlier = make_turn(turns, session.session_id, "乙", created_at="2026-01-01T00:30:00+01:00")
    first = summaries.add(
        SummaryRow(
            summary_id="",
            session_id=session.session_id,
            covers_turn_ids=json.dumps([later.turn_id]),
            text="后写的时间戳更早",
            model="fake-model",
            created_at="2026-01-01T00:30:00+01:00",
        )
    )
    second = summaries.add(
        SummaryRow(
            summary_id="",
            session_id=session.session_id,
            covers_turn_ids=json.dumps([earlier.turn_id]),
            text="后写的时间戳更晚",
            model="fake-model",
            created_at="2026-01-01T00:00:00+00:00",
        )
    )
    assert [row.summary_id for row in summaries.list_for_session(session.session_id)] == [
        first.summary_id,
        second.summary_id,
    ]


def test_summary_rejects_empty_coverage(store: Store) -> None:
    session = make_session(SessionRepo(store))
    with pytest.raises(ValueError, match="at least one turn"):
        SummaryRepo(store).add(
            SummaryRow(
                summary_id="",
                session_id=session.session_id,
                covers_turn_ids=json.dumps([]),
                text="空摘要",
                model="fake-model",
                created_at="",
            )
        )


def test_summary_round_trip_and_latest(store: Store) -> None:
    sessions = SessionRepo(store)
    turns = TurnRepo(store)
    summaries = SummaryRepo(store)
    session = make_session(sessions)
    covered = [make_turn(turns, session.session_id, f"第{i}条") for i in range(2)]
    s1 = summaries.add(
        SummaryRow(
            summary_id="",
            session_id=session.session_id,
            covers_turn_ids=json.dumps([covered[0].turn_id]),
            text="第一份",
            model="fake-model",
            created_at="",
        )
    )
    summaries.add(
        SummaryRow(
            summary_id="",
            session_id=session.session_id,
            covers_turn_ids=json.dumps([covered[1].turn_id]),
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


def make_old_001_db(path: Path) -> None:
    """Create the exact schema-1 database an earlier deployment would have."""
    sql = (
        Path(__file__).resolve().parents[2]
        / "src"
        / "agent"
        / "store"
        / "migrations"
        / "001_init.sql"
    ).read_text(encoding="utf-8")
    conn = sqlite3.connect(path)
    try:
        conn.executescript(sql)
        conn.execute(
            "CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"
        )
        conn.execute("INSERT INTO schema_migrations (version, applied_at) VALUES (1, ?)", (PAST,))
        conn.commit()
    finally:
        conn.close()


def backup_db(source: Path, destination: Path) -> None:
    src = sqlite3.connect(source)
    dst = sqlite3.connect(destination)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()


def make_topic_row(
    session_id: str, *, title: str = "杭州的城市变化", content_type: str = "question"
) -> TopicRow:
    return TopicRow(
        session_id=session_id,
        title=title,
        url="https://www.zhihu.com/question/1",
        content_type=content_type,
        author=None,
        retrieved_at="2026-06-01T08:00:00+00:00",
        text="杭州这些年的城市变化很快。",
        authorized=True,
        created_at="",
    )


def test_topic_round_trip_and_session_cascade(store: Store) -> None:
    sessions = SessionRepo(store)
    topics = TopicRepo(store)
    session = make_session(sessions)
    stored = topics.add(make_topic_row(session.session_id))
    assert stored.created_at
    assert topics.get(session.session_id) == stored
    assert topics.get("missing") is None

    store.conn.execute("DELETE FROM sessions WHERE session_id = ?", (session.session_id,))
    store.conn.commit()
    assert topics.get(session.session_id) is None


def test_topic_requires_an_existing_session_and_is_unique(store: Store) -> None:
    topics = TopicRepo(store)
    with pytest.raises(ValueError, match="constraint"):
        topics.add(make_topic_row("no-such-session"))
    session = make_session(SessionRepo(store))
    topics.add(make_topic_row(session.session_id))
    with pytest.raises(ValueError, match="constraint"):
        topics.add(make_topic_row(session.session_id))


def test_topic_snapshot_is_immutable(store: Store) -> None:
    session = make_session(SessionRepo(store))
    topic = TopicRepo(store).add(make_topic_row(session.session_id))
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        store.conn.execute(
            "UPDATE session_topics SET title = 'changed' WHERE session_id = ?",
            (session.session_id,),
        )
    store.conn.rollback()
    assert TopicRepo(store).get(session.session_id) == topic


def test_session_add_with_topic_is_atomic_and_returns_both_rows(store: Store) -> None:
    session, topic = SessionRepo(store).add_with_topic(
        SessionRow(
            session_id="",
            character_id="su-shi",
            character_version="1",
            user_id="u1",
            created_at="",
        ),
        make_topic_row(""),
    )
    assert topic is not None
    assert topic.session_id == session.session_id
    assert TopicRepo(store).get(session.session_id) == topic


def test_memory_list_for_user_filters(store: Store) -> None:
    memories = MemoryRepo(store)
    confirmed = make_memory(memories, status="confirmed", content="确认的记忆")
    candidate = make_memory(memories, status="candidate", content="候选的记忆")
    make_memory(memories, user="u2", content="别人的记忆")
    assert [row.memory_id for row in memories.list_for_user("u1")] == [
        confirmed.memory_id,
        candidate.memory_id,
    ]
    assert [row.memory_id for row in memories.list_for_user("u1", status="confirmed")] == [
        confirmed.memory_id
    ]


def test_existing_001_database_upgrades_and_backup_restores(tmp_path: Path) -> None:
    db_path = tmp_path / "agent.db"
    make_old_001_db(db_path)

    store = Store(db_path)
    session = make_session(SessionRepo(store))
    turn = make_turn(TurnRepo(store), session.session_id, "旧对话")
    memory = make_memory(MemoryRepo(store), content="旧记忆")
    store.close()

    backup_path = tmp_path / "agent.db.bak"
    backup_db(db_path, backup_path)

    upgraded = Store(db_path)
    apply_migrations(upgraded)
    versions = [row[0] for row in upgraded.conn.execute("SELECT version FROM schema_migrations")]
    assert versions == [1, 2]
    assert SessionRepo(upgraded).get(session.session_id) == session
    assert TurnRepo(upgraded).list_for_session(session.session_id) == [turn]
    assert MemoryRepo(upgraded).get(memory.memory_id) == memory
    assert upgraded.conn.execute("SELECT COUNT(*) FROM session_topics").fetchone()[0] == 0
    upgraded.close()

    # Roll back by restoring the verified backup; the 002 table and ledger row vanish.
    for suffix in ("-wal", "-shm"):
        Path(str(db_path) + suffix).unlink(missing_ok=True)
    backup_db(backup_path, db_path)
    restored = Store(db_path)
    versions = [row[0] for row in restored.conn.execute("SELECT version FROM schema_migrations")]
    assert versions == [1]
    assert SessionRepo(restored).get(session.session_id) == session
    assert TurnRepo(restored).list_for_session(session.session_id) == [turn]
    assert MemoryRepo(restored).get(memory.memory_id) == memory
    assert (
        restored.conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='session_topics'"
        ).fetchone()
        is None
    )
    restored.close()


def test_failed_migration_rolls_back_ddl_and_ledger(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "agent.db"
    make_old_001_db(db_path)
    store = Store(db_path)
    good_sql = migration_module._MIGRATIONS[0][1]
    failing_sql = "CREATE TABLE migration_probe (x INTEGER); INSERT INTO missing_table VALUES (1);"
    monkeypatch.setattr(migration_module, "_MIGRATIONS", [(1, good_sql), (2, failing_sql)])
    with pytest.raises(MigrationError, match="migration 2 failed"):
        apply_migrations(store)
    versions = [row[0] for row in store.conn.execute("SELECT version FROM schema_migrations")]
    assert versions == [1]
    assert (
        store.conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='migration_probe'"
        ).fetchone()
        is None
    )
    store.close()
