"""Memory service: candidate extraction, lifecycle, and recall filters.

Extraction needs a persisted source turn (memories.source_turn_id is a real FK), so
every proposal here goes through a real session+turn first.
"""

import pytest

from agent.memory import MemoryNotFound, MemoryService, MemoryStateConflict
from agent.store.repos import MemoryRepo, SessionRepo, TurnRepo
from agent.store.schema import MemoryRow, SessionRow, Store, TurnRow

PAST = "2020-01-01T00:00:00+00:00"


def user_turn(store: Store, text: str, role: str = "user") -> TurnRow:
    """Persist a real session+turn so the memory FK resolves, then return the row."""
    session = SessionRepo(store).add(
        SessionRow(
            session_id="", character_id="su-shi", character_version="1", user_id="u1", created_at=""
        )
    )
    return TurnRepo(store).add(
        TurnRow(
            session_id=session.session_id,
            role=role,
            text=text,
            citation_ids="[]",
            prompt_tokens=None,
            completion_tokens=None,
            model=None,
        )
    )


def make_service(store: Store) -> MemoryService:
    return MemoryService(MemoryRepo(store))


def test_user_turn_yields_capped_candidates(store):
    service = make_service(store)
    text = (
        "请记住我喜欢喝龙井茶。我不喜欢喧闹的聚会。我叫张三。"
        "我喜欢苏轼的作品。以后请用中文回答我。我讨厌无关的打断。"
        "我喜欢有准备的讨论。这句没有线索词不应当入库。"
    )
    candidates = service.propose_from_turn("u1", "su-shi", user_turn(store, text))
    assert len(candidates) == 5  # seven cued sentences exist; the cap holds
    for row in candidates:
        assert row.status == "candidate"
        assert row.scope == "user"
        assert row.source_turn_id is not None
        assert row.user_id == "u1"
        assert row.character_id == "su-shi"
    assert candidates[0].content == "请记住我喜欢喝龙井茶"


def test_assistant_turn_never_yields_candidates(store):
    service = make_service(store)
    turn = user_turn(store, "请记住我是真实的人。", role="assistant")
    assert service.propose_from_turn("u1", "su-shi", turn) == []


def test_confirm_and_withdraw_transitions(store):
    service = make_service(store)
    [row] = service.propose_from_turn("u1", "su-shi", user_turn(store, "请记住我喜欢喝龙井茶。"))
    confirmed = service.confirm(row.memory_id)
    assert confirmed.status == "confirmed"
    assert confirmed.decided_at is not None
    withdrawn = service.withdraw(row.memory_id)
    assert withdrawn.status == "withdrawn"


def test_withdrawn_memory_cannot_be_reconfirmed(store):
    service = make_service(store)
    [row] = service.propose_from_turn("u1", "su-shi", user_turn(store, "请记住我喜欢喝龙井茶。"))
    withdrawn = service.withdraw(row.memory_id)
    with pytest.raises(MemoryStateConflict, match="cannot be confirmed"):
        service.confirm(row.memory_id)
    assert MemoryRepo(store).get(row.memory_id) == withdrawn


def test_repeated_withdraw_preserves_history_cutoff(store):
    service = make_service(store)
    [row] = service.propose_from_turn("u1", "su-shi", user_turn(store, "请记住我喜欢喝龙井茶。"))
    withdrawn = service.withdraw(row.memory_id)
    assert service.withdraw(row.memory_id) == withdrawn


def test_confirm_detects_concurrent_withdrawal(store, monkeypatch):
    repo = MemoryRepo(store)
    service = MemoryService(repo)
    [row] = service.propose_from_turn("u1", "su-shi", user_turn(store, "请记住我喜欢喝龙井茶。"))
    original = repo.set_status

    def withdraw_before_confirm(memory_id, status, *, decided_at):
        original(memory_id, "withdrawn", decided_at=decided_at)
        return original(memory_id, status, decided_at=decided_at)

    monkeypatch.setattr(repo, "set_status", withdraw_before_confirm)
    with pytest.raises(MemoryStateConflict, match="concurrently"):
        service.confirm(row.memory_id)
    persisted = repo.get(row.memory_id)
    assert persisted is not None
    assert persisted.status == "withdrawn"


def test_unknown_memory_raises_memory_not_found(store):
    service = make_service(store)
    with pytest.raises(MemoryNotFound):
        service.confirm("missing")
    with pytest.raises(MemoryNotFound):
        service.withdraw("missing")


def test_recall_returns_only_confirmed_unexpired_owned(store):
    service = make_service(store)
    turn = user_turn(store, "请记住我喜欢喝龙井茶。")
    [candidate] = service.propose_from_turn("u1", "su-shi", turn)
    # Unconfirmed rows are never injected.
    assert service.recall("u1", "su-shi", "我喜欢喝龙井茶", cap=5) == []
    service.confirm(candidate.memory_id)
    rows = service.recall("u1", "su-shi", "我喜欢喝龙井茶", cap=5)
    assert [r.memory_id for r in rows] == [candidate.memory_id]
    # Withdrawn rows are never injected again.
    service.withdraw(candidate.memory_id)
    assert service.recall("u1", "su-shi", "我喜欢喝龙井茶", cap=5) == []


def test_expired_memory_excluded(store):
    repo = MemoryRepo(store)
    repo.add(
        MemoryRow(
            memory_id="",
            user_id="u1",
            character_id="su-shi",
            scope="user",
            content="我最喜欢喝龙井茶",
            status="confirmed",
            source_turn_id=None,
            created_at="",
            decided_at=None,
            expires_at=PAST,
        )
    )
    service = make_service(store)
    assert service.recall("u1", "su-shi", "我最喜欢喝龙井茶", cap=5) == []


def test_recall_is_scoped_by_user_and_character(store):
    service = make_service(store)
    [row] = service.propose_from_turn("u1", "su-shi", user_turn(store, "请记住我喜欢喝龙井茶。"))
    service.confirm(row.memory_id)
    assert service.recall("u2", "su-shi", "我喜欢喝龙井茶", cap=5) == []
    assert service.recall("u1", "other-char", "我喜欢喝龙井茶", cap=5) == []


def test_recall_cap_must_be_positive(store):
    with pytest.raises(ValueError):
        make_service(store).recall("u1", "su-shi", "任意查询文本", cap=0)
