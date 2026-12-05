"""Source adapter seam: typed hits, documents, errors, and the protocol Part 3 implements.

Part 2 receives adapters by constructor injection and only ever sees these shapes.
An empty search result means "nothing found" — never a masked failure; failures raise
SourceUnavailable / SourceNotFound.
"""

from dataclasses import dataclass
from typing import Protocol

__all__ = [
    "SourceAdapter",
    "SourceDocument",
    "SourceError",
    "SourceHit",
    "SourceNotFound",
    "SourceUnavailable",
]


@dataclass(frozen=True)
class SourceHit:
    """One search result: metadata and a snippet only, never the full text."""

    source_id: str
    title: str
    url: str
    license: str
    snippet: str
    accessed_at: str  # UTC ISO-8601


@dataclass(frozen=True)
class SourceDocument:
    """A fetched document with its citable location and license terms."""

    source_id: str
    title: str
    url: str
    license: str
    accessed_at: str  # UTC ISO-8601
    location: str  # citable location: page, paragraph, or archive number
    text: str


class SourceError(Exception):
    """Base class for source adapter failures."""


class SourceUnavailable(SourceError):
    """The source could not be reached (network, timeout, rate limit)."""


class SourceNotFound(SourceError):
    """The requested source_id does not exist."""


class SourceAdapter(Protocol):
    """Read-only source adapter protocol; implementations live in Part 3."""

    def search(self, query: str, *, limit: int = 5) -> list[SourceHit]: ...

    def fetch(self, source_id: str) -> SourceDocument: ...
