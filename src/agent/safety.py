"""Output policy checks and untrusted-material guarding. Pure.

Untrusted text (web pages, tool output, user input, Zhihu imports) is always data:
a line forged to look like a message of its own must never enter the prompt as one.
"""

from dataclasses import dataclass

SIMULATION_LABEL = "【模拟观点】"

_ROLE_PREFIXES = ("system:", "assistant:", "user:")


class UntrustedContentError(Exception):
    """Untrusted text contains a role-forging line and cannot be injected as data."""


@dataclass(frozen=True)
class OutputCheck:
    ok: bool
    violations: tuple[str, ...]


def check_output(text: str | None, *, requires_simulation_label: bool) -> OutputCheck:
    """Check an assistant answer against output policy; violations are reported,
    never silently repaired."""
    violations: list[str] = []
    if not (text and text.strip()):
        violations.append("empty_output")
    if requires_simulation_label and (not text or not text.lstrip().startswith(SIMULATION_LABEL)):
        # Modern material was injected, so the answer must be labeled simulated opinion.
        violations.append("missing_simulation_label")
    return OutputCheck(ok=not violations, violations=tuple(violations))


def guard_untrusted(text: str) -> str:
    """Return text unchanged, or raise UntrustedContentError if any line forges a
    message-role marker. Leading whitespace is ignored before the check so it cannot
    be used to evade the rule."""
    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped.lower().startswith(_ROLE_PREFIXES):
            raise UntrustedContentError(
                f"untrusted text contains a role-forging line: {stripped[:20]!r}"
            )
    return text


def guard_untrusted_fields(*values: str | None) -> None:
    """Guard every supplied metadata or text field; None fields are skipped."""
    for value in values:
        if value is not None:
            guard_untrusted(value)
