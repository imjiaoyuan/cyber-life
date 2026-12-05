"""Contract tests for src/contracts/adapters.py: dataclass shapes, typed error
family, and the SourceAdapter protocol surface."""

from dataclasses import FrozenInstanceError

import pytest

from contracts.adapters import (
    SourceAdapter,
    SourceDocument,
    SourceError,
    SourceHit,
    SourceNotFound,
    SourceUnavailable,
)


def make_hit() -> SourceHit:
    return SourceHit(
        source_id="s1",
        title="苏轼年谱",
        url="https://example.com/su-nianpu",
        license="CC0",
        snippet="元祐四年，苏轼以龙图阁学士知杭州。",
        accessed_at="2026-06-01T00:00:00+00:00",
    )


def make_document() -> SourceDocument:
    return SourceDocument(
        source_id="s1",
        title="苏轼年谱",
        url="https://example.com/su-nianpu",
        license="CC0",
        accessed_at="2026-06-01T00:00:00+00:00",
        location="p12 第3段",
        text="元祐四年，苏轼以龙图阁学士知杭州。",
    )


def test_source_hit_carries_search_metadata_and_is_frozen() -> None:
    hit = make_hit()
    assert hit.source_id == "s1"
    assert hit.title == "苏轼年谱"
    assert hit.url == "https://example.com/su-nianpu"
    assert hit.license == "CC0"
    assert hit.snippet.startswith("元祐四年")
    assert hit.accessed_at == "2026-06-01T00:00:00+00:00"
    with pytest.raises(FrozenInstanceError):
        hit.title = "改"  # type: ignore[misc]


def test_source_document_carries_citable_location_and_is_frozen() -> None:
    doc = make_document()
    assert doc.source_id == "s1"
    assert doc.location == "p12 第3段"
    assert doc.text.startswith("元祐四年")
    assert doc.accessed_at == "2026-06-01T00:00:00+00:00"
    with pytest.raises(FrozenInstanceError):
        doc.text = "改"  # type: ignore[misc]


def test_source_unavailable_is_a_source_error() -> None:
    assert issubclass(SourceUnavailable, SourceError)


def test_source_not_found_is_a_source_error() -> None:
    assert issubclass(SourceNotFound, SourceError)


def test_stub_adapter_satisfies_source_adapter_protocol() -> None:
    class StubAdapter:
        """Structural SourceAdapter implementation backed by fixed documents."""

        def __init__(self, documents: dict[str, SourceDocument]) -> None:
            self._documents = documents

        def search(self, query: str, *, limit: int = 5) -> list[SourceHit]:
            hits = [
                SourceHit(
                    source_id=key,
                    title=doc.title,
                    url=doc.url,
                    license=doc.license,
                    snippet=doc.text[:20],
                    accessed_at=doc.accessed_at,
                )
                for key, doc in self._documents.items()
                if query in doc.text
            ]
            return hits[:limit]

        def fetch(self, source_id: str) -> SourceDocument:
            return self._documents[source_id]

    documents = {"s1": make_document()}
    adapter: SourceAdapter = StubAdapter(documents)  # type-level conformance check
    hits = adapter.search("苏轼", limit=1)
    assert len(hits) == 1
    assert hits[0].source_id == "s1"
    assert adapter.fetch("s1") is documents["s1"]
