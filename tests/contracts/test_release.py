"""Contract tests for src/contracts/release.py, written from the seams document
(docs/agent-core-seams.md), not from the implementation: strict manifest parsing
with all problems collected into one ManifestError."""

import hashlib
from typing import Any

import pytest

from contracts.release import (
    MANIFEST_SCHEMA_VERSION,
    SUPPORTED_SCHEMA_VERSIONS,
    ManifestError,
    parse_manifest,
)


def persona_sha256(sections: list[dict[str, Any]]) -> str:
    joined = "".join(section["text"] for section in sections)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


def base_manifest() -> dict[str, Any]:
    """A valid schema-2 manifest dict; mirrors conftest.make_manifest_dict."""
    sections: list[dict[str, Any]] = [
        {"key": "identity", "title": "身份", "text": "苏轼是北宋文人。", "claim_ids": ["c1"]},
        {"key": "voice", "title": "语气", "text": "语气温和而直接。", "claim_ids": ["c1"]},
    ]
    evidence: list[dict[str, Any]] = [
        {
            "claim_id": "c1",
            "text": "苏轼在杭州任知州。",
            "source_ref": "《宋史》卷三百三十八",
            "confidence": "high",
            "period": "1089-1091",
        }
    ]
    return {
        "schema_version": 2,
        "character_id": "su-shi",
        "display_name": "苏轼",
        "language": "zh-CN",
        "persona_version": "1",
        "simulated_period": {"label": "晚年年间的苏轼", "start": "1089", "end": "1101"},
        "knowledge_boundary": "不知道苏轼去世之后的事情。",
        "persona_sections": sections,
        "evidence_index": evidence,
        "checksums": {"persona_sha256": persona_sha256(sections)},
    }


def test_schema_version_constants_match_contract() -> None:
    assert MANIFEST_SCHEMA_VERSION == 2
    assert SUPPORTED_SCHEMA_VERSIONS == {1, 2}


def test_v2_manifest_parses_into_documented_shapes() -> None:
    manifest = parse_manifest(base_manifest())
    assert manifest.schema_version == 2
    assert manifest.character_id == "su-shi"
    assert manifest.display_name == "苏轼"
    assert manifest.language == "zh-CN"
    assert manifest.persona_version == "1"
    assert manifest.simulated_period.label == "晚年年间的苏轼"
    assert manifest.simulated_period.start == "1089"
    assert manifest.simulated_period.end == "1101"
    assert manifest.knowledge_boundary == "不知道苏轼去世之后的事情。"
    assert [section.key for section in manifest.persona_sections] == ["identity", "voice"]
    assert manifest.persona_sections[0].claim_ids == ("c1",)
    assert manifest.evidence_index[0].confidence == "high"
    assert manifest.evidence_index[0].source_ref == "《宋史》卷三百三十八"


def test_v1_manifest_without_language_normalizes_to_zh_cn() -> None:
    manifest_dict = base_manifest()
    manifest_dict["schema_version"] = 1
    del manifest_dict["language"]
    manifest = parse_manifest(manifest_dict)
    assert manifest.schema_version == 1
    assert manifest.language == "zh-CN"


def test_unknown_top_level_key_rejected() -> None:
    manifest_dict = base_manifest()
    manifest_dict["bogus_key"] = 1
    with pytest.raises(ManifestError):
        parse_manifest(manifest_dict)


def test_bad_confidence_rejected() -> None:
    manifest_dict = base_manifest()
    manifest_dict["evidence_index"][0]["confidence"] = "verified"
    with pytest.raises(ManifestError):
        parse_manifest(manifest_dict)


def test_missing_required_field_rejected() -> None:
    manifest_dict = base_manifest()
    del manifest_dict["display_name"]
    with pytest.raises(ManifestError):
        parse_manifest(manifest_dict)


def test_non_mapping_checksums_rejected() -> None:
    manifest_dict = base_manifest()
    manifest_dict["checksums"] = "deadbeef"
    with pytest.raises(ManifestError):
        parse_manifest(manifest_dict)


def test_non_string_checksum_value_rejected() -> None:
    manifest_dict = base_manifest()
    manifest_dict["checksums"] = {"persona_sha256": 123}
    with pytest.raises(ManifestError):
        parse_manifest(manifest_dict)


def test_all_problems_collected_into_one_error() -> None:
    manifest_dict = base_manifest()
    manifest_dict["bogus_key"] = True
    del manifest_dict["display_name"]
    manifest_dict["evidence_index"][0]["confidence"] = "verified"
    with pytest.raises(ManifestError) as excinfo:
        parse_manifest(manifest_dict)
    message = str(excinfo.value)
    assert "bogus_key" in message
    assert "display_name" in message
    assert "verified" in message


def test_empty_character_id_rejected() -> None:
    manifest_dict = base_manifest()
    manifest_dict["character_id"] = ""
    with pytest.raises(ManifestError):
        parse_manifest(manifest_dict)


def test_empty_persona_sections_rejected() -> None:
    manifest_dict = base_manifest()
    manifest_dict["persona_sections"] = []
    with pytest.raises(ManifestError):
        parse_manifest(manifest_dict)


def test_unsupported_future_schema_version_rejected() -> None:
    manifest_dict = base_manifest()
    manifest_dict["schema_version"] = 3
    with pytest.raises(ManifestError):
        parse_manifest(manifest_dict)
