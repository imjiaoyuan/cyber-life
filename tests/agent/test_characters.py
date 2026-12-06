"""Release loading: verification, strict failures, no partial loads."""

import pytest

from agent.characters import ReleaseError, load_release


def test_valid_release_loads_and_verifies(make_release):
    manifest = load_release(make_release())
    assert manifest.character_id == "su-shi"
    assert manifest.display_name == "苏轼"
    assert manifest.evidence_index[0].claim_id == "c1"


def test_tampered_persona_fails_checksum(make_release, manifest_dict):
    import copy

    tampered = copy.deepcopy(manifest_dict)
    tampered["persona_sections"][0]["text"] += "（被篡改）"
    with pytest.raises(ReleaseError) as excinfo:
        load_release(make_release(tampered))
    assert "checksum" in str(excinfo.value)


def test_missing_manifest_file_fails(make_release):
    directory = make_release()
    (directory / "manifest.json").unlink()
    with pytest.raises(ReleaseError) as excinfo:
        load_release(directory)
    assert "cannot read" in str(excinfo.value)


def test_invalid_json_fails(make_release):
    directory = make_release()
    (directory / "manifest.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(ReleaseError) as excinfo:
        load_release(directory)
    assert "not valid JSON" in str(excinfo.value)


def test_schema_violation_fails(make_release, manifest_dict):
    bad = dict(manifest_dict)
    bad["bogus_key"] = True
    with pytest.raises(ReleaseError) as excinfo:
        load_release(make_release(bad))
    assert "failed validation" in str(excinfo.value)


def test_missing_persona_checksum_fails(make_release, manifest_dict):
    bad = dict(manifest_dict)
    bad["checksums"] = {"other": "abc"}
    with pytest.raises(ReleaseError) as excinfo:
        load_release(make_release(bad))
    assert "persona_sha256" in str(excinfo.value)


def test_v1_release_still_loads(make_release, manifest_dict):
    v1 = dict(manifest_dict)
    v1["schema_version"] = 1
    del v1["language"]
    manifest = load_release(make_release(v1))
    assert manifest.schema_version == 1
    assert manifest.language == "zh-CN"


def test_missing_directory_fails(tmp_path):
    with pytest.raises(ReleaseError):
        load_release(tmp_path / "does-not-exist" / "release")


@pytest.mark.parametrize("payload", ["[]", "[1, 2]", '"text"', "3", "null", "true"])
def test_non_object_json_fails(make_release, payload: str):
    directory = make_release()
    (directory / "manifest.json").write_text(payload, encoding="utf-8")
    with pytest.raises(ReleaseError):
        load_release(directory)


def test_dangling_claim_reference_fails(make_release, manifest_dict):
    import copy

    bad = copy.deepcopy(manifest_dict)
    bad["persona_sections"][0]["claim_ids"] = ["c9"]
    with pytest.raises(ReleaseError) as excinfo:
        load_release(make_release(bad))
    assert "unknown claim ids" in str(excinfo.value)


def test_malformed_persona_checksum_fails(make_release, manifest_dict):
    bad = dict(manifest_dict)
    bad["checksums"] = {"persona_sha256": "not-a-sha256"}
    with pytest.raises(ReleaseError) as excinfo:
        load_release(make_release(bad))
    assert "persona_sha256" in str(excinfo.value)


def test_v1_release_without_claim_ids_still_loads(make_release, manifest_dict):
    import copy

    v1 = copy.deepcopy(manifest_dict)
    v1["schema_version"] = 1
    del v1["language"]
    for section in v1["persona_sections"]:
        del section["claim_ids"]
    manifest = load_release(make_release(v1))
    assert manifest.schema_version == 1
    assert [section.claim_ids for section in manifest.persona_sections] == [(), ()]


def test_v1_release_with_empty_claim_ids_still_loads(make_release, manifest_dict):
    import copy

    v1 = copy.deepcopy(manifest_dict)
    v1["schema_version"] = 1
    del v1["language"]
    for section in v1["persona_sections"]:
        section["claim_ids"] = []
    manifest = load_release(make_release(v1))
    assert [section.claim_ids for section in manifest.persona_sections] == [(), ()]


def test_v2_section_without_claim_ids_fails(make_release, manifest_dict):
    import copy

    bad = copy.deepcopy(manifest_dict)
    del bad["persona_sections"][1]["claim_ids"]
    with pytest.raises(ReleaseError) as excinfo:
        load_release(make_release(bad))
    assert "claim_ids" in str(excinfo.value)
