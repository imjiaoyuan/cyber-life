"""Character release manifest: the versioned contract Part 3 produces and Part 2 loads.

Parsing is strict — unknown keys at any level, missing fields, duplicates, dangling claim
references, and bad values are collected into one ManifestError; nothing is defaulted
silently except the documented v1→v2 language normalization. Released packages are
immutable; changes create a new version, and this parser accepts schema versions N and
N-1.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

MANIFEST_SCHEMA_VERSION = 2
SUPPORTED_SCHEMA_VERSIONS = {1, 2}

_CONFIDENCES = frozenset({"high", "medium", "low"})

# Citations name topic and modern material as ``topic:<url>`` / ``modern:<url>``; a claim
# id in either namespace would let evidence masquerade as external material.
_RESERVED_CLAIM_PREFIXES = ("topic:", "modern:")

_SHA256_HEX = re.compile(r"[0-9a-f]{64}")

_PERIOD_KEYS = frozenset({"label", "start", "end"})
_SECTION_KEYS = frozenset({"key", "title", "text", "claim_ids"})
_EVIDENCE_KEYS = frozenset({"claim_id", "text", "source_ref", "confidence", "period"})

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
    problems: list[str],
    obj: Mapping[str, Any],
    key: str,
    *,
    nonempty: bool = True,
    where: str = "",
) -> None:
    value = obj.get(key)
    if not isinstance(value, str) or (nonempty and not value.strip()):
        problems.append(f"{where}{key} must be a non-empty string, got {value!r}")


def _reject_unknown_keys(
    problems: list[str], obj: Mapping[str, Any], allowed: frozenset[str], where: str
) -> None:
    unknown = sorted(str(key) for key in obj if key not in allowed)
    if unknown:
        problems.append(f"unknown {where} keys: {', '.join(unknown)}")


def _check_claim_id(problems: list[str], value: Any, where: str) -> None:
    """Check one claim id; callers track accepted ids for duplicate/dangling checks."""
    if not isinstance(value, str) or not value.strip():
        problems.append(f"{where} must be a non-empty string, got {value!r}")
    elif value.startswith(_RESERVED_CLAIM_PREFIXES):
        problems.append(
            f"{where} must not use a reserved citation prefix "
            f"({', '.join(_RESERVED_CLAIM_PREFIXES)}), got {value!r}"
        )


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
    _reject_unknown_keys(problems, obj, frozenset(allowed), "top-level")

    for key in ("character_id", "display_name", "persona_version", "knowledge_boundary"):
        _require_str(problems, obj, key)
    if not is_v1:
        _require_str(problems, obj, "language")

    character_id = obj.get("character_id")
    if isinstance(character_id, str) and not character_id.strip():
        problems.append("character_id must not be empty")

    simulated_period = _parse_period(obj.get("simulated_period"), problems)
    evidence = _parse_evidence(obj.get("evidence_index"), problems)
    # Sections are checked last so their claim references can be resolved against the
    # evidence index parsed above.
    sections = _parse_sections(
        obj.get("persona_sections"),
        problems,
        {ref.claim_id for ref in evidence},
        require_claim_ids=not is_v1,
    )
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
    _reject_unknown_keys(problems, value, _PERIOD_KEYS, "simulated_period")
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


def _parse_sections(
    value: Any,
    problems: list[str],
    known_claim_ids: set[str],
    *,
    require_claim_ids: bool,
) -> tuple[PersonaSection, ...]:
    """Parse persona sections in manifest order.

    Schema 2 requires every section to cite at least one evidence claim, so a reviewed
    persona rule cannot stand on no evidence at all. Schema 1 predates that rule: its
    ``claim_ids`` stays optional and may be empty, while any id it does carry must be
    unique and must resolve against the evidence index.
    """
    if not isinstance(value, list):
        problems.append(f"persona_sections must be a list, got {value!r}")
        return ()
    sections: list[PersonaSection] = []
    seen_keys: set[str] = set()
    for index, section in enumerate(value):
        where = f"persona_sections[{index}]"
        if not isinstance(section, Mapping):
            problems.append(f"{where} must be a mapping, got {section!r}")
            continue
        _reject_unknown_keys(problems, section, _SECTION_KEYS, where)
        for key in ("key", "title", "text"):
            _require_str(problems, section, key, where=f"{where}.")
        section_key = section.get("key")
        if isinstance(section_key, str) and section_key.strip():
            if section_key in seen_keys:
                problems.append(f"duplicate persona_sections key: {section_key!r}")
            seen_keys.add(section_key)
        if "claim_ids" not in section:
            if require_claim_ids:
                problems.append(f"{where}.claim_ids is required for schema version 2")
            claim_ids = []
        else:
            claim_ids = section["claim_ids"]
            if not isinstance(claim_ids, list):
                problems.append(f"{where}.claim_ids must be a list, got {claim_ids!r}")
                claim_ids = []
            elif require_claim_ids and not claim_ids:
                problems.append(f"{where}.claim_ids must not be empty")
        checked: list[str] = []
        for position, claim_id in enumerate(claim_ids):
            _check_claim_id(problems, claim_id, f"{where}.claim_ids[{position}]")
            if not isinstance(claim_id, str) or not claim_id.strip():
                continue
            if claim_id in checked:
                problems.append(f"{where}.claim_ids repeats {claim_id!r}")
            checked.append(claim_id)
        dangling = sorted(claim_id for claim_id in checked if claim_id not in known_claim_ids)
        if dangling:
            problems.append(
                f"{where}.claim_ids references unknown claim ids: {', '.join(dangling)}"
            )
        sections.append(
            PersonaSection(
                key=section.get("key", ""),
                title=section.get("title", ""),
                text=section.get("text", ""),
                claim_ids=tuple(checked),
            )
        )
    return tuple(sections)


def _parse_evidence(value: Any, problems: list[str]) -> tuple[EvidenceRef, ...]:
    if not isinstance(value, list):
        problems.append(f"evidence_index must be a list, got {value!r}")
        return ()
    refs: list[EvidenceRef] = []
    seen_claim_ids: set[str] = set()
    for index, ref in enumerate(value):
        where = f"evidence_index[{index}]"
        if not isinstance(ref, Mapping):
            problems.append(f"{where} must be a mapping, got {ref!r}")
            continue
        _reject_unknown_keys(problems, ref, _EVIDENCE_KEYS, where)
        claim_id = ref.get("claim_id")
        _check_claim_id(problems, claim_id, f"{where}.claim_id")
        if isinstance(claim_id, str) and claim_id.strip():
            if claim_id in seen_claim_ids:
                problems.append(f"duplicate evidence_index claim_id: {claim_id!r}")
            seen_claim_ids.add(claim_id)
        for key in ("text", "source_ref", "period"):
            _require_str(problems, ref, key, where=f"{where}.")
        confidence = ref.get("confidence")
        # isinstance first: a list/dict confidence is unhashable and would raise TypeError.
        if not isinstance(confidence, str) or confidence not in _CONFIDENCES:
            problems.append(
                f"{where}.confidence must be one of {sorted(_CONFIDENCES)}, got {confidence!r}"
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
    # Only the documented checksum is format-checked; extra keys stay valid so older or
    # future packages cannot be rejected here. Presence is the loader's check.
    persona_digest = checksums.get("persona_sha256")
    if persona_digest is not None and not _SHA256_HEX.fullmatch(persona_digest):
        problems.append(
            f"checksums.persona_sha256 must be 64 lowercase hex characters, got {persona_digest!r}"
        )
    return checksums
