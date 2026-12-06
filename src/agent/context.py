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
    (modern 0 survives longest, memory 2 drops first). A required block is never
    dropped: if it cannot fit, the request fails with ContextBudgetError instead of
    silently answering without material the caller promised to use.
    """

    category: str
    source: str
    scope: str
    text: str
    priority: int
    required: bool = False

    def __post_init__(self) -> None:
        if self.category not in _ALLOWED_CATEGORIES:
            raise ValueError(f"invalid dynamic block category: {self.category!r}")


@dataclass(frozen=True)
class BuiltContext:
    """The composed messages plus the blocks that actually survived budgeting."""

    messages: list[ChatMessage]
    included_blocks: tuple[DynamicBlock, ...]


def estimate_tokens(text: str, chars_per_token: float) -> int:
    """Ceiling estimate of the token count for text."""
    if chars_per_token <= 0:
        raise ValueError(f"chars_per_token must be positive, got {chars_per_token}")
    return math.ceil(len(text) / chars_per_token)


def _render_block(block: DynamicBlock) -> str:
    return f"【{block.category}|{block.source}|{block.scope}】\n{block.text}"


def build_context(
    prefix: PersonaPrefix,
    blocks: Sequence[DynamicBlock],
    recent_turns: Sequence[TurnRow],
    current_input: str,
    budget: Budget,
) -> BuiltContext:
    """Compose messages and report which blocks survived the budget.

    Layout is [system(prefix), user(labeled blocks), *recent turns, user(current_input)].
    Drop order: optional blocks with the highest priority value first (ties drop the
    later-in-list block), then the oldest recent turns. Required blocks, the prefix,
    and the current input are never dropped; if they alone exceed the limit, raise
    ContextBudgetError instead of returning a prompt that lost promised material.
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
        optional = [index for index, block in enumerate(remaining_blocks) if not block.required]
        if optional:
            # max() with the index in the key keeps tie-breaking deterministic.
            drop = max(optional, key=lambda i: (remaining_blocks[i].priority, i))
            del remaining_blocks[drop]
        elif remaining_turns:
            remaining_turns.pop(0)
        else:
            raise ContextBudgetError(
                "prompt over budget even after dropping all optional material: "
                f"estimated={estimated_total()} limit={limit}"
            )

    messages: list[ChatMessage] = [ChatMessage("system", prefix.text)]
    if remaining_blocks:
        rendered = "\n\n".join(_render_block(b) for b in remaining_blocks)
        messages.append(ChatMessage("user", rendered))
    messages.extend(ChatMessage(turn.role, turn.text) for turn in remaining_turns)
    messages.append(ChatMessage("user", current_input))
    return BuiltContext(messages=messages, included_blocks=tuple(remaining_blocks))


def build_messages(
    prefix: PersonaPrefix,
    blocks: Sequence[DynamicBlock],
    recent_turns: Sequence[TurnRow],
    current_input: str,
    budget: Budget,
) -> list[ChatMessage]:
    """Compatibility wrapper around build_context returning only the messages."""
    return build_context(prefix, blocks, recent_turns, current_input, budget).messages
