"""Stable persona prefix composition. Pure and deterministic: same inputs produce
byte-identical text — no timestamps, mood, user info, or random content.

Safety rules are placed first inside the prefix so they outrank persona text when the
model resolves conflicts; system-level rules still outrank anything composed here.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from contracts.release import CharacterManifest

PERSONA_TEMPLATE_VERSION = "1"


@dataclass(frozen=True)
class PersonaPrefix:
    """The stable system-prompt part of every request, keyed by character version."""

    character_id: str
    persona_version: str
    template_version: str
    text: str


def compose_prefix(manifest: CharacterManifest, *, safety_rules: Sequence[str]) -> PersonaPrefix:
    """Render the stable prefix: safety rules, identity block, persona sections in order."""
    lines: list[str] = list(safety_rules)
    lines.append(
        f"{manifest.display_name}"
        f"（语言：{manifest.language}｜模拟时期：{manifest.simulated_period.label}）"
    )
    lines.append(manifest.knowledge_boundary)
    for section in manifest.persona_sections:
        lines.append(f"【{section.title}】{section.text}")
    return PersonaPrefix(
        character_id=manifest.character_id,
        persona_version=manifest.persona_version,
        template_version=PERSONA_TEMPLATE_VERSION,
        text="\n".join(lines),
    )
