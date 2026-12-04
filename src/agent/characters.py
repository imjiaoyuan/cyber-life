"""Release-package loading and verification (read-only; packaging is Part 3).

A release directory must contain ``manifest.json``; the parsed manifest's persona
checksum is verified against the persona section texts before the character is usable.
Any failure — missing or unreadable file, invalid JSON, schema violation, checksum
mismatch — raises ReleaseError: never a partial load, never defaults.
"""

import hashlib
import json
from pathlib import Path

from contracts.release import CharacterManifest, ManifestError, parse_manifest


class ReleaseError(Exception):
    """The release package is missing, malformed, or fails checksum verification."""


def load_release(directory: Path) -> CharacterManifest:
    """Load and verify a character release from ``directory/manifest.json``."""
    path = directory / "manifest.json"
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ReleaseError(f"cannot read release manifest: {path}") from exc
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ReleaseError(f"release manifest is not valid JSON: {path}") from exc
    try:
        manifest = parse_manifest(obj)
    except ManifestError as exc:
        raise ReleaseError(f"release manifest failed validation: {path}: {exc}") from exc

    expected = manifest.checksums.get("persona_sha256")
    if expected is None:
        raise ReleaseError(f"release manifest checksums lack persona_sha256: {path}")
    digest = hashlib.sha256(
        "".join(section.text for section in manifest.persona_sections).encode("utf-8")
    ).hexdigest()
    if expected != digest:
        raise ReleaseError(
            f"persona checksum mismatch for {manifest.character_id}: "
            f"expected {expected}, computed {digest}"
        )
    return manifest
