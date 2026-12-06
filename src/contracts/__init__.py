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
from .api import (
    CharacterOut,
    ChatOut,
    ChatRequest,
    EvidenceOut,
    HealthOut,
    MemoryAction,
    MemoryOut,
    ModernMaterialIn,
    PersonaSectionOut,
    SessionCreate,
    SessionOut,
    SimulatedPeriodOut,
    TurnOut,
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
from .topic import TopicContentType, TopicMaterial

__all__ = [
    "MANIFEST_SCHEMA_VERSION",
    "SUPPORTED_SCHEMA_VERSIONS",
    "CharacterManifest",
    "CharacterOut",
    "ChatOut",
    "ChatRequest",
    "EvidenceOut",
    "EvidenceRef",
    "HealthOut",
    "ManifestError",
    "MemoryAction",
    "MemoryOut",
    "ModernMaterialIn",
    "PersonaSection",
    "PersonaSectionOut",
    "SessionCreate",
    "SessionOut",
    "SimulatedPeriod",
    "SimulatedPeriodOut",
    "SourceAdapter",
    "SourceDocument",
    "SourceError",
    "SourceHit",
    "SourceNotFound",
    "SourceUnavailable",
    "TopicContentType",
    "TopicMaterial",
    "TurnOut",
    "parse_manifest",
]
