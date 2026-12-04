"""Evidence selection and labeled dynamic-block composition. Pure: no I/O, no model calls.

Evidence is scored by character-bigram overlap (the query-side counterpart of the
trigram FTS used for memory storage). Modern material is guarded here, the last gate
before untrusted user-provided text enters a prompt.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from contracts.release import EvidenceRef

from .context import DynamicBlock
from .safety import guard_untrusted
from .store.schema import MemoryRow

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


def blocks_for(
    evidence: Sequence[EvidenceRef],
    memories: Sequence[MemoryRow],
    modern: ModernMaterial | None,
) -> list[DynamicBlock]:
    """Build labeled dynamic blocks: evidence (priority 1), memory (2), modern (0).

    One block per item so the budget can drop the least relevant piece first; callers
    pass evidence in relevance order and the least relevant sits last in its priority
    tier. Modern text passes guard_untrusted here even though ModernMaterial already
    validated it: this module is the injection boundary, so it re-checks. Modern scope
    is "user" because the material is user-provided and this pure layer has no user id.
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
    if modern is not None:
        blocks.append(
            DynamicBlock(
                category="modern",
                source=f"{modern.url} {modern.retrieved_at}",
                scope="user",
                text=f"{modern.title}\n{guard_untrusted(modern.text)}",
                priority=0,
            )
        )
    return blocks
