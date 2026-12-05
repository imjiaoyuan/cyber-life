"""Shared cross-part data shapes and protocols.

Imports nothing from ``agent``; every seam between parts crosses here as typed
objects — never raw dicts, never ORM rows.
"""

from .adapters import (
    SourceAdapter,
    SourceDocument,
    SourceError,
    SourceHit,
    SourceNotFound,
    SourceUnavailable,
)
from .release import (
    MANIFEST_SCHEMA_VERSION,
    SUPPORTED_SCHEMA_VERSIONS,
    CharacterManifest,
    EvidenceRef,
    ManifestError,
    PersonaSection,
    SimulatedPeriod,
    parse_manifest,
)

__all__ = [
    "MANIFEST_SCHEMA_VERSION",
    "SUPPORTED_SCHEMA_VERSIONS",
    "CharacterManifest",
    "EvidenceRef",
    "ManifestError",
    "PersonaSection",
    "SimulatedPeriod",
    "SourceAdapter",
    "SourceDocument",
    "SourceError",
    "SourceHit",
    "SourceNotFound",
    "SourceUnavailable",
    "parse_manifest",
]
