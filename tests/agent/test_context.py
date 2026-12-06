"""Context composition: layout, budget drop order, and the explicit failure path."""

import pytest

from agent.context import (
    Budget,
    ContextBudgetError,
    DynamicBlock,
    build_context,
    build_messages,
    estimate_tokens,
)
from agent.persona import PersonaPrefix
from agent.store.schema import TurnRow

PREFIX = PersonaPrefix(
    character_id="su-shi", persona_version="1", template_version="1", text="前缀文本" * 20
)


def turn(role: str, text: str) -> TurnRow:
    return TurnRow(
        session_id="s",
        role=role,
        text=text,
        citation_ids="[]",
        prompt_tokens=None,
        completion_tokens=None,
        model=None,
    )


def block(category: str, text: str, priority: int, source: str = "src") -> DynamicBlock:
    return DynamicBlock(category=category, source=source, scope="u1", text=text, priority=priority)


def test_estimate_tokens_ceils():
    assert estimate_tokens("abcd", 3) == 2
    assert estimate_tokens("abc", 3) == 1
    with pytest.raises(ValueError):
        estimate_tokens("abc", 0)


def test_invalid_block_category_rejected():
    with pytest.raises(ValueError, match="category"):
        DynamicBlock(category="system", source="s", scope="u", text="t", priority=1)


def test_layout_system_blocks_turns_input():
    messages = build_messages(
        PREFIX,
        [block("evidence", "证据文本", 1, source="c1")],
        [turn("user", "旧话"), turn("assistant", "旧答")],
        "当前问题",
        Budget(max_prompt_tokens=10000, safety_margin_tokens=10, estimated_chars_per_token=1.0),
    )
    assert [m.role for m in messages] == ["system", "user", "user", "assistant", "user"]
    assert messages[0].content == PREFIX.text
    assert "【evidence|c1|u1】" in messages[1].content
    assert "证据文本" in messages[1].content
    assert messages[-1].content == "当前问题"


def test_no_blocks_means_no_blocks_message():
    messages = build_messages(
        PREFIX,
        [],
        [],
        "问题",
        Budget(max_prompt_tokens=10000, safety_margin_tokens=10, estimated_chars_per_token=1.0),
    )
    assert [m.role for m in messages] == ["system", "user"]


def test_higher_priority_dropped_first():
    # Mandatory parts estimate 84 tokens (prefix 80 + input 4); with limit 120 both
    # blocks do not fit (124), the priority-2 block drops first, evidence survives (105).
    budget = Budget(max_prompt_tokens=120, safety_margin_tokens=0, estimated_chars_per_token=1.0)
    messages = build_messages(
        PREFIX,
        [block("evidence", "证据", 1), block("memory", "记忆", 2)],
        [],
        "当前问题",
        budget,
    )
    rendered = messages[1].content
    assert "记忆" not in rendered
    assert "证据" in rendered


def test_oldest_turn_dropped_after_blocks():
    # Mandatory 84 + three 4-char turns = 96; limit 93 drops exactly the oldest turn.
    budget = Budget(max_prompt_tokens=93, safety_margin_tokens=0, estimated_chars_per_token=1.0)
    messages = build_messages(
        PREFIX,
        [],
        [turn("user", "最旧的话"), turn("assistant", "次新的话"), turn("user", "最新的话")],
        "当前问题",
        budget,
    )
    contents = [m.content for m in messages]
    assert "最旧的话" not in contents
    assert "最新的话" in contents


def test_prefix_and_input_never_dropped():
    # The budget exactly fits the mandatory parts: nothing may be dropped.
    budget = Budget(max_prompt_tokens=84, safety_margin_tokens=0, estimated_chars_per_token=1.0)
    messages = build_messages(PREFIX, [], [], "当前问题", budget)
    assert messages[0].content == PREFIX.text
    assert messages[-1].content == "当前问题"


def test_impossible_budget_raises_explicitly():
    budget = Budget(max_prompt_tokens=15, safety_margin_tokens=5, estimated_chars_per_token=1.0)
    with pytest.raises(ContextBudgetError):
        build_messages(PREFIX, [], [], "当前问题", budget)


def required_block(category: str, text: str, priority: int = 0) -> DynamicBlock:
    return DynamicBlock(
        category=category,
        source="required-src",
        scope="u1",
        text=text,
        priority=priority,
        required=True,
    )


def test_required_block_is_not_dropped_for_optional_material() -> None:
    budget = Budget(max_prompt_tokens=140, safety_margin_tokens=0, estimated_chars_per_token=1.0)
    built = build_context(
        PREFIX,
        [block("memory", "可选记忆" * 5, 2), required_block("modern", "必需材料" * 5)],
        [],
        "问题",
        budget,
    )
    rendered = built.messages[1].content
    assert "必需材料" in rendered
    assert "可选记忆" not in rendered
    assert [b.required for b in built.included_blocks] == [True]


def test_required_block_over_budget_raises_even_with_optional_blocks() -> None:
    budget = Budget(max_prompt_tokens=90, safety_margin_tokens=0, estimated_chars_per_token=1.0)
    with pytest.raises(ContextBudgetError, match="required|optional"):
        build_context(
            PREFIX,
            [block("memory", "可选", 2), required_block("modern", "必需材料" * 10)],
            [],
            "问题",
            budget,
        )


def test_required_blocks_and_turns_error_only_after_turns_dropped() -> None:
    budget = Budget(max_prompt_tokens=96, safety_margin_tokens=0, estimated_chars_per_token=1.0)
    with pytest.raises(ContextBudgetError):
        build_context(
            PREFIX,
            [required_block("modern", "必需" * 4)],
            [turn("user", "旧话")],
            "问题",
            budget,
        )
