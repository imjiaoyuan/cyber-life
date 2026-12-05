"""Fail-fast configuration from the environment.

Required values abort startup; optional values carry documented defaults. Every
problem is collected and reported at once — never a silent default for a required
value, never a half-configured core.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

__all__ = ["AgentConfig", "ConfigError", "load_config"]


class ConfigError(Exception):
    """The environment is missing or misconfiguring required values."""


@dataclass(frozen=True)
class AgentConfig:
    """Everything the core needs at runtime; see load_config for the env names."""

    api_key: str
    base_url: str
    model: str
    context_limit_tokens: int
    max_output_tokens: int
    db_path: Path
    summary_threshold_turns: int
    memory_recall_cap: int
    request_timeout_s: float = 60.0
    max_retries: int = 2
    safety_margin_tokens: int = 1024
    estimated_chars_per_token: float = 2.5


def _required(env: Mapping[str, str], name: str, problems: list[str]) -> str:
    value = env.get(name, "")
    if not value.strip():
        problems.append(f"missing required env {name}")
    return value


def _required_int(
    env: Mapping[str, str], name: str, problems: list[str], *, minimum: int = 1
) -> int | None:
    raw = _required(env, name, problems)
    if not raw.strip():
        return None
    try:
        value = int(raw)
    except ValueError:
        problems.append(f"env {name} must be an integer, got {raw!r}")
        return None
    if value < minimum:
        problems.append(f"env {name} must be >= {minimum}, got {value}")
        return None
    return value


def _optional_int(env: Mapping[str, str], name: str, problems: list[str], default: int) -> int:
    raw = env.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw)
    except ValueError:
        problems.append(f"env {name} must be an integer, got {raw!r}")
        return default


def _optional_float(
    env: Mapping[str, str], name: str, problems: list[str], default: float
) -> float:
    raw = env.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = float(raw)
    except ValueError:
        problems.append(f"env {name} must be a number, got {raw!r}")
        return default
    if value <= 0:
        problems.append(f"env {name} must be > 0, got {value}")
        return default
    return value


def load_config(env: Mapping[str, str] = os.environ) -> AgentConfig:
    """Build AgentConfig from the environment; raises ConfigError listing all problems."""
    problems: list[str] = []

    api_key = _required(env, "DEEPSEEK_API_KEY", problems)
    base_url = _required(env, "DEEPSEEK_BASE_URL", problems)
    model = _required(env, "DEEPSEEK_MODEL", problems)
    db_raw = _required(env, "CYBERLIFE_DB", problems)

    context_limit = _required_int(env, "CYBERLIFE_CONTEXT_TOKENS", problems)
    max_output = _required_int(env, "CYBERLIFE_MAX_OUTPUT_TOKENS", problems)
    summary_threshold = _required_int(env, "CYBERLIFE_SUMMARY_THRESHOLD_TURNS", problems)
    recall_cap = _required_int(env, "CYBERLIFE_MEMORY_RECALL_CAP", problems)

    request_timeout_s = _optional_float(env, "CYBERLIFE_REQUEST_TIMEOUT_S", problems, 60.0)
    max_retries = _optional_int(env, "CYBERLIFE_MAX_RETRIES", problems, 2)
    if max_retries < 0:
        problems.append(f"env CYBERLIFE_MAX_RETRIES must be >= 0, got {max_retries}")
        max_retries = 2
    safety_margin = _optional_int(env, "CYBERLIFE_SAFETY_MARGIN_TOKENS", problems, 1024)
    chars_per_token = _optional_float(env, "CYBERLIFE_ESTIMATED_CHARS_PER_TOKEN", problems, 2.5)

    if context_limit is not None and max_output is not None and max_output > context_limit:
        problems.append(
            f"CYBERLIFE_MAX_OUTPUT_TOKENS ({max_output}) must be <= "
            f"CYBERLIFE_CONTEXT_TOKENS ({context_limit})"
        )
    if context_limit is not None and safety_margin >= context_limit:
        problems.append(
            f"CYBERLIFE_SAFETY_MARGIN_TOKENS ({safety_margin}) must be < "
            f"CYBERLIFE_CONTEXT_TOKENS ({context_limit})"
        )

    if problems:
        raise ConfigError("invalid configuration: " + "; ".join(problems))

    assert context_limit is not None and max_output is not None  # guaranteed above
    assert summary_threshold is not None and recall_cap is not None
    return AgentConfig(
        api_key=api_key,
        base_url=base_url,
        model=model,
        context_limit_tokens=context_limit,
        max_output_tokens=max_output,
        db_path=Path(db_raw),
        summary_threshold_turns=summary_threshold,
        memory_recall_cap=recall_cap,
        request_timeout_s=request_timeout_s,
        max_retries=max_retries,
        safety_margin_tokens=safety_margin,
        estimated_chars_per_token=chars_per_token,
    )
