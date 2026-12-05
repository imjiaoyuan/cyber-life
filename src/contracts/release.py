"""Character release manifest: the versioned contract Part 3 produces and Part 2 loads.

Parsing is strict — unknown keys, missing fields, and bad values are collected into one
ManifestError; nothing is defaulted silently except the documented v1→v2 language
normalization. Released packages are immutable; changes create a new version, and this
parser accepts schema versions N and N-1.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

MANIFEST_SCHEMA_VERSION = 2
SUPPORTED_SCHEMA_VERSIONS = {1, 2}

_CONFIDENCES = frozenset({"high", "medium", "low"})

_TOP_LEVEL_KEYS_V2 = frozenset(
    {
        "schema_version",
        "character_id",
        "display_name",
        "language",
        "persona_version",
        "simulated_period",
        "knowledge_boundary",
        "persona_sections",
        "evidence_index",
        "checksums",
    }
)

__all__ = [
    "MANIFEST_SCHEMA_VERSION",
    "SUPPORTED_SCHEMA_VERSIONS",
    "CharacterManifest",
    "EvidenceRef",
    "ManifestError",
    "PersonaSection",
    "SimulatedPeriod",
    "parse_manifest",
]


class ManifestError(Exception):
    """The manifest violates the release schema; the message lists every problem."""


@dataclass(frozen=True)
class SimulatedPeriod:
    """The life stage or time range being simulated."""

    label: str
    start: str | None
    end: str | None


@dataclass(frozen=True)
class EvidenceRef:
    """One reviewed claim with its source location and confidence."""

    claim_id: str
    text: str
    source_ref: str
    confidence: str
    period: str


@dataclass(frozen=True)
class PersonaSection:
    """One ordered section of the reviewed persona, tied to evidence claim ids."""

    key: str
    title: str
    text: str
    claim_ids: tuple[str, ...]


@dataclass(frozen=True)
class CharacterManifest:
    """A validated character release manifest."""

    schema_version: int
    character_id: str
    display_name: str
    language: str
    persona_version: str
    simulated_period: SimulatedPeriod
    knowledge_boundary: str
    persona_sections: tuple[PersonaSection, ...]
    evidence_index: tuple[EvidenceRef, ...]
    checksums: Mapping[str, str]


def _require_str(
    problems: list[str], obj: Mapping[str, Any], key: str, *, nonempty: bool = True
) -> None:
    value = obj.get(key)
    if not isinstance(value, str) or (nonempty and not value.strip()):
        problems.append(f"{key} must be a non-empty string, got {value!r}")


def parse_manifest(obj: Mapping[str, Any]) -> CharacterManifest:
    """Validate a manifest mapping strictly and build the frozen record.

    All problems are collected and reported in a single ManifestError. Schema version
    1 lacks ``language`` and normalizes to "zh-CN" (v1 packages predate the language
    field); any other unsupported version is rejected outright.
    """
    if not isinstance(obj, Mapping):
        raise ManifestError(f"manifest must be a mapping, got {type(obj).__name__}")

    problems: list[str] = []

    version = obj.get("schema_version")
    if not isinstance(version, int) or isinstance(version, bool):
        problems.append(f"schema_version must be an integer, got {version!r}")
        version = None
    elif version not in SUPPORTED_SCHEMA_VERSIONS:
        supported = sorted(SUPPORTED_SCHEMA_VERSIONS)
        problems.append(f"unsupported schema_version {version!r}; supported: {supported}")
        version = None

    is_v1 = version == 1
    allowed = _TOP_LEVEL_KEYS_V2 - ({"language"} if is_v1 else set())
    unknown = sorted(str(key) for key in obj if key not in allowed)
    if unknown:
        problems.append(f"unknown top-level keys: {', '.join(unknown)}")

    for key in ("character_id", "display_name", "persona_version", "knowledge_boundary"):
        _require_str(problems, obj, key)
    if not is_v1:
        _require_str(problems, obj, "language")

    character_id = obj.get("character_id")
    if isinstance(character_id, str) and not character_id.strip():
        problems.append("character_id must not be empty")

    simulated_period = _parse_period(obj.get("simulated_period"), problems)
    sections = _parse_sections(obj.get("persona_sections"), problems)
    evidence = _parse_evidence(obj.get("evidence_index"), problems)
    checksums = _parse_checksums(obj.get("checksums"), problems)

    if not sections:
        problems.append("persona_sections must contain at least one section")

    if problems:
        raise ManifestError("invalid manifest: " + "; ".join(problems))

    assert version is not None  # guaranteed by the validation above
    return CharacterManifest(
        schema_version=version,
        character_id=obj["character_id"],
        display_name=obj["display_name"],
        # Documented v1 normalization, never applied silently to v2 packages.
        language=obj["language"] if not is_v1 else "zh-CN",
        persona_version=obj["persona_version"],
        simulated_period=simulated_period,
        knowledge_boundary=obj["knowledge_boundary"],
        persona_sections=sections,
        evidence_index=evidence,
        checksums=checksums,
    )


def _parse_period(value: Any, problems: list[str]) -> SimulatedPeriod:
    if not isinstance(value, Mapping):
        problems.append(f"simulated_period must be a mapping, got {value!r}")
        return SimulatedPeriod(label="", start=None, end=None)
    label = value.get("label")
    if not isinstance(label, str) or not label.strip():
        problems.append(f"simulated_period.label must be a non-empty string, got {label!r}")
    start = value.get("start")
    end = value.get("end")
    for key, bound in (("start", start), ("end", end)):
        if bound is not None and not isinstance(bound, str):
            problems.append(f"simulated_period.{key} must be a string or null, got {bound!r}")
    return SimulatedPeriod(
        label=label if isinstance(label, str) else "",
        start=start if isinstance(start, str) else None,
        end=end if isinstance(end, str) else None,
    )


def _parse_sections(value: Any, problems: list[str]) -> tuple[PersonaSection, ...]:
    if not isinstance(value, list):
        problems.append(f"persona_sections must be a list, got {value!r}")
        return ()
    sections: list[PersonaSection] = []
    for index, section in enumerate(value):
        if not isinstance(section, Mapping):
            problems.append(f"persona_sections[{index}] must be a mapping, got {section!r}")
            continue
        for key in ("key", "title", "text"):
            entry = section.get(key)
            if not isinstance(entry, str) or not entry.strip():
                problems.append(
                    f"persona_sections[{index}].{key} must be a non-empty string, got {entry!r}"
                )
        claim_ids = section.get("claim_ids", [])
        if not isinstance(claim_ids, list) or not all(isinstance(c, str) and c for c in claim_ids):
            problems.append(
                f"persona_sections[{index}].claim_ids must be a list of non-empty strings, "
                f"got {claim_ids!r}"
            )
            claim_ids = []
        sections.append(
            PersonaSection(
                key=section.get("key", ""),
                title=section.get("title", ""),
                text=section.get("text", ""),
                claim_ids=tuple(claim_ids),
            )
        )
    return tuple(sections)


def _parse_evidence(value: Any, problems: list[str]) -> tuple[EvidenceRef, ...]:
    if not isinstance(value, list):
        problems.append(f"evidence_index must be a list, got {value!r}")
        return ()
    refs: list[EvidenceRef] = []
    for index, ref in enumerate(value):
        if not isinstance(ref, Mapping):
            problems.append(f"evidence_index[{index}] must be a mapping, got {ref!r}")
            continue
        claim_id = ref.get("claim_id")
        if not isinstance(claim_id, str) or not claim_id.strip():
            problems.append(f"evidence_index[{index}].claim_id must be a non-empty string")
        for key in ("text", "source_ref", "period"):
            entry = ref.get(key)
            if not isinstance(entry, str):
                problems.append(f"evidence_index[{index}].{key} must be a string, got {entry!r}")
        confidence = ref.get("confidence")
        if confidence not in _CONFIDENCES:
            problems.append(
                f"evidence_index[{index}].confidence must be one of "
                f"{sorted(_CONFIDENCES)}, got {confidence!r}"
            )
        refs.append(
            EvidenceRef(
                claim_id=claim_id if isinstance(claim_id, str) else "",
                text=ref.get("text", ""),
                source_ref=ref.get("source_ref", ""),
                confidence=confidence if isinstance(confidence, str) else "",
                period=ref.get("period", ""),
            )
        )
    return tuple(refs)


def _parse_checksums(value: Any, problems: list[str]) -> dict[str, str]:
    if not isinstance(value, Mapping):
        problems.append(
            f"checksums must be a mapping of string keys to string values, got {value!r}"
        )
        return {}
    checksums: dict[str, str] = {}
    for key, digest in value.items():
        if not isinstance(digest, str):
            problems.append(f"checksums[{key!r}] must be a string, got {digest!r}")
            continue
        checksums[str(key)] = digest
    return checksums
