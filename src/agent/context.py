"""Context composition and token budgeting. Pure: no I/O, no model calls.

Token counts are honest estimates (chars/token) used only to trigger work — never a
guarantee of API-side accounting. When the budget cannot hold even the mandatory parts
(prefix + current input), raise ContextBudgetError: explicit failure beats silent
truncation.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

from .model_client import ChatMessage
from .persona import PersonaPrefix
from .store.schema import TurnRow

_ALLOWED_CATEGORIES = frozenset({"evidence", "memory", "modern", "summary"})


class ContextBudgetError(Exception):
    """The mandatory prompt parts alone exceed the available token budget."""


@dataclass(frozen=True)
class Budget:
    max_prompt_tokens: int
    safety_margin_tokens: int
    estimated_chars_per_token: float


@dataclass(frozen=True)
class DynamicBlock:
    """One piece of typed dynamic material injected into the user turn.

    category ∈ {"evidence","memory","modern","summary"}; source names claim ids,
    memory ids, url+retrieved_at, or the summary id; scope is the user_id or
    "character". priority: higher = dropped first when the budget is exceeded
    (modern 0 survives longest, memory 2 drops first).
    """

    category: str
    source: str
    scope: str
    text: str
    priority: int

    def __post_init__(self) -> None:
        if self.category not in _ALLOWED_CATEGORIES:
            raise ValueError(f"invalid dynamic block category: {self.category!r}")


def estimate_tokens(text: str, chars_per_token: float) -> int:
    """Ceiling estimate of the token count for text."""
    if chars_per_token <= 0:
        raise ValueError(f"chars_per_token must be positive, got {chars_per_token}")
    return math.ceil(len(text) / chars_per_token)


def _render_block(block: DynamicBlock) -> str:
    return f"【{block.category}|{block.source}|{block.scope}】\n{block.text}"


def build_messages(
    prefix: PersonaPrefix,
    blocks: Sequence[DynamicBlock],
    recent_turns: Sequence[TurnRow],
    current_input: str,
    budget: Budget,
) -> list[ChatMessage]:
    """Compose [system(prefix), user(labeled blocks), *recent turns, user(current_input)],
    dropping material until the estimated prompt fits the budget minus the safety margin.

    Drop order: blocks with the highest priority value first (lower = dropped first, ties
    dropped later-in-list first), then the oldest recent turns. Prefix and current input
    are never dropped.
    """
    limit = budget.max_prompt_tokens - budget.safety_margin_tokens
    chars = budget.estimated_chars_per_token
    remaining_blocks = list(blocks)
    remaining_turns = list(recent_turns)

    def estimated_total() -> int:
        total = estimate_tokens(prefix.text, chars) + estimate_tokens(current_input, chars)
        total += sum(estimate_tokens(_render_block(b), chars) for b in remaining_blocks)
        total += sum(estimate_tokens(t.text, chars) for t in remaining_turns)
        return total

    while estimated_total() > limit:
        if remaining_blocks:
            # max() with the index in the key keeps tie-breaking deterministic.
            drop = max(
                range(len(remaining_blocks)),
                key=lambda i: (remaining_blocks[i].priority, i),
            )
            del remaining_blocks[drop]
        elif remaining_turns:
            remaining_turns.pop(0)
        else:
            raise ContextBudgetError(
                "prompt over budget even after dropping all dynamic material: "
                f"estimated={estimated_total()} limit={limit}"
            )

    messages: list[ChatMessage] = [ChatMessage("system", prefix.text)]
    if remaining_blocks:
        rendered = "\n\n".join(_render_block(b) for b in remaining_blocks)
        messages.append(ChatMessage("user", rendered))
    messages.extend(ChatMessage(turn.role, turn.text) for turn in remaining_turns)
    messages.append(ChatMessage("user", current_input))
    return messages
