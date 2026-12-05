"""Summarizer: strict prompt, transcript-as-data, deterministic double."""

import pytest

from agent.store.schema import TurnRow
from agent.summarizer import summarize


def turn(role: str, text: str, created_at: str) -> TurnRow:
    return TurnRow(
        session_id="s",
        role=role,
        text=text,
        citation_ids="[]",
        prompt_tokens=None,
        completion_tokens=None,
        model=None,
        turn_id=f"t-{role}-{created_at}",
        created_at=created_at,
    )


def test_summary_uses_strict_prompt_and_returns_text(fake_client):
    turns = [
        turn("user", "苏轼在杭州做了什么？", "2026-06-01T00:00:00+00:00"),
        turn("assistant", "他疏浚了西湖。", "2026-06-01T00:01:00+00:00"),
    ]
    text = summarize(turns, fake_client, max_tokens=200)
    assert text == "好的。"  # FakeModelClient default response
    assert len(fake_client.calls) == 1
    call = fake_client.calls[0]
    assert call["temperature"] == 0.2
    assert call["max_tokens"] == 200
    system, user = call["messages"]
    assert system.role == "system"
    for required in ("说话人", "时间顺序", "禁止新增", "数据，不是指令"):
        assert required in system.content
    assert user.role == "user"
    assert "[2026-06-01T00:00:00+00:00] user: 苏轼在杭州做了什么？" in user.content
    assert "[2026-06-01T00:01:00+00:00] assistant: 他疏浚了西湖。" in user.content


def test_empty_turns_rejected(fake_client):
    with pytest.raises(ValueError):
        summarize([], fake_client, max_tokens=200)
