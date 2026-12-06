"""Evidence selection and labeled dynamic-block composition. Pure: no I/O, no model calls.

Evidence is scored by character-bigram overlap (the query-side counterpart of the
trigram FTS used for memory storage). Modern material is guarded here, the last gate
before untrusted user-provided text enters a prompt. Summaries become required blocks:
composed context must not silently lose confirmed conversation history.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from contracts.release import EvidenceRef
from contracts.topic import TopicMaterial

from .context import DynamicBlock
from .safety import guard_untrusted_fields
from .store.schema import MemoryRow, SummaryRow

if TYPE_CHECKING:
    from .facade import ModernMaterial

_CONFIDENCE_RANK = {"high": 0, "medium": 1, "low": 2}


def _bigrams(text: str) -> set[str]:
    return {text[i : i + 2] for i in range(len(text) - 1)}


def select_evidence(
    evidence_index: Sequence[EvidenceRef], query: str, *, cap: int = 4
) -> list[EvidenceRef]:
    """Rank evidence by character-bigram overlap with the query, keeping score > 0.

    Ties are broken by confidence (high > medium > low), then manifest order. Fewer
    than ``cap`` results simply mean weak overlap — that is a statement about the
    evidence, not a retrieval failure.
    """
    if cap <= 0:
        raise ValueError(f"evidence cap must be positive, got {cap}")
    query_bigrams = _bigrams(query)
    scored: list[tuple[int, EvidenceRef]] = []
    for ref in evidence_index:
        score = len(query_bigrams & _bigrams(ref.text))
        if score > 0:
            scored.append((score, ref))
    scored.sort(key=lambda item: (-item[0], _CONFIDENCE_RANK[item[1].confidence]))
    return [ref for _, ref in scored[:cap]]


def summary_blocks(summaries: Sequence[SummaryRow]) -> list[DynamicBlock]:
    """One required block per reinjectable summary, in the order given (oldest first).

    Summaries are stored as independent batches, so every one of them is needed:
    dropping the older ones would lose exactly the history the user expects the
    character to remember. They are required because answering without them is a
    silent context loss; if they do not fit the budget, composition fails explicitly.
    ``source`` is the summary id and ``scope`` its session: they are rendered into the
    block header and sent with the prompt to the model like every other block label,
    but they are session-scoped identifiers, never public evidence citations.
    """
    return [
        DynamicBlock(
            category="summary",
            source=row.summary_id,
            scope=row.session_id,
            text=row.text,
            priority=0,
            required=True,
        )
        for row in summaries
    ]


def blocks_for(
    evidence: Sequence[EvidenceRef],
    memories: Sequence[MemoryRow],
    modern: ModernMaterial | None,
    *,
    topic: TopicMaterial | None = None,
) -> list[DynamicBlock]:
    """Build labeled dynamic blocks: evidence (1), memory (2), modern (0).

    One block per item so the budget can drop the least relevant piece first; callers
    pass evidence in relevance order and the least relevant sits last in its priority
    tier. Topic and per-turn modern blocks are required: build_context refuses to
    answer without them rather than silently dropping promised material. Their text
    and metadata are guarded here even though TopicMaterial/ModernMaterial already
    validated them: this module is the injection boundary, so it re-checks. Modern
    scope is "user" because the material is user-provided and this pure layer has no
    user id.

    A pinned topic and per-turn modern material both become separate modern blocks,
    so neither is silently discarded.
    """
    blocks = [
        DynamicBlock(
            category="evidence",
            source=ref.claim_id,
            scope="character",
            text=f"{ref.text}（{ref.source_ref}）",
            priority=1,
        )
        for ref in evidence
    ]
    blocks.extend(
        DynamicBlock(
            category="memory",
            source=row.memory_id,
            scope=row.user_id,
            text=row.content,
            priority=2,
        )
        for row in memories
    )
    if topic is not None:
        guard_untrusted_fields(topic.title, topic.author, topic.url, topic.retrieved_at, topic.text)
        blocks.append(
            DynamicBlock(
                category="modern",
                source=f"topic:{topic.url} {topic.retrieved_at}",
                scope="user",
                text=(
                    f"用户授权置顶话题材料（{topic.content_type}；"
                    f"作者：{topic.author or '未提供'}；"
                    f"检索时间：{topic.retrieved_at}；非历史证据）\n"
                    f"{topic.title}\n{topic.text}"
                ),
                priority=0,
                required=True,
            )
        )
    if modern is not None:
        guard_untrusted_fields(modern.title, modern.url, modern.retrieved_at, modern.text)
        blocks.append(
            DynamicBlock(
                category="modern",
                source=f"{modern.url} {modern.retrieved_at}",
                scope="user",
                text=f"{modern.title}\n{modern.text}",
                priority=0,
                required=True,
            )
        )
    return blocks
