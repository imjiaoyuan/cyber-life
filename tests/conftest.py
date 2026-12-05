"""Shared fixtures: an offline scripted model client, a release-package builder,
a migrated tmp store, and a wired AgentCore. No test talks to the network: the
model client is always faked and the store is a SQLite file under tmp_path."""

import hashlib
import json
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest

from agent.config import AgentConfig
from agent.facade import AgentCore
from agent.model_client import ChatMessage, CompletionResult, ModelClient, ModelError
from agent.store.migrations import apply_migrations
from agent.store.schema import Store
from contracts.release import CharacterManifest, parse_manifest

# Persona content mirrored by the local base manifest in tests/contracts/test_release.py;
# keep the two in sync so facade-level citations (claim "c1") stay predictable.
_PERSONA_SECTIONS: list[dict[str, Any]] = [
    {"key": "identity", "title": "身份", "text": "苏轼是北宋文人。", "claim_ids": ["c1"]},
    {"key": "voice", "title": "语气", "text": "语气温和而直接。", "claim_ids": ["c1"]},
]
_EVIDENCE_INDEX: list[dict[str, Any]] = [
    {
        "claim_id": "c1",
        "text": "苏轼在杭州任知州。",
        "source_ref": "《宋史》卷三百三十八",
        "confidence": "high",
        "period": "1089-1091",
    },
]


class FakeModelClient(ModelClient):
    """Scripted, deterministic ModelClient double: records every complete() call
    (messages, temperature, max_tokens), replays canned responses, and never
    touches the network. Tests set ``responses`` or ``fail_with`` directly."""

    prompt_tokens = 12
    completion_tokens = 7
    model_name = "fake-model"

    def __init__(self, responses: Sequence[str] = ("好的。",)) -> None:
        self.responses: tuple[str, ...] = tuple(responses)
        self.fail_with: ModelError | None = None
        self.calls: list[dict[str, Any]] = []
        self._index = 0

    def complete(
        self, messages: Sequence[ChatMessage], *, temperature: float, max_tokens: int
    ) -> CompletionResult:
        self.calls.append(
            {"messages": list(messages), "temperature": temperature, "max_tokens": max_tokens}
        )
        if self.fail_with is not None:
            raise self.fail_with
        text = self.responses[min(self._index, len(self.responses) - 1)]
        self._index += 1
        return CompletionResult(
            text=text,
            model=self.model_name,
            prompt_tokens=self.prompt_tokens,
            completion_tokens=self.completion_tokens,
            finish_reason="stop",
        )


def make_manifest_dict() -> dict[str, Any]:
    """A valid schema-2 manifest dict with the persona checksum already computed."""
    sections = [dict(section) for section in _PERSONA_SECTIONS]
    joined = "".join(section["text"] for section in sections)
    return {
        "schema_version": 2,
        "character_id": "su-shi",
        "display_name": "苏轼",
        "language": "zh-CN",
        "persona_version": "1",
        "simulated_period": {"label": "晚年年间的苏轼", "start": "1089", "end": "1101"},
        "knowledge_boundary": "不知道苏轼去世之后的事情。",
        "persona_sections": sections,
        "evidence_index": [dict(ref) for ref in _EVIDENCE_INDEX],
        "checksums": {"persona_sha256": hashlib.sha256(joined.encode("utf-8")).hexdigest()},
    }


@pytest.fixture
def fake_client() -> FakeModelClient:
    return FakeModelClient()


@pytest.fixture
def manifest_dict() -> dict[str, Any]:
    return make_manifest_dict()


@pytest.fixture
def make_release(tmp_path: Path) -> Callable[..., Path]:
    """Write a manifest.json release directory under tmp_path and return its path."""

    def _make(manifest: dict[str, Any] | None = None, *, name: str = "release") -> Path:
        directory = tmp_path / name
        directory.mkdir(parents=True, exist_ok=True)
        payload = manifest if manifest is not None else make_manifest_dict()
        (directory / "manifest.json").write_text(
            json.dumps(payload, ensure_ascii=False), encoding="utf-8"
        )
        return directory

    return _make


@pytest.fixture
def manifest(manifest_dict: dict[str, Any]) -> CharacterManifest:
    return parse_manifest(manifest_dict)


@pytest.fixture
def config(tmp_path: Path) -> AgentConfig:
    return AgentConfig(
        api_key="test-key",
        base_url="http://127.0.0.1:9",
        model="fake-model",
        request_timeout_s=5.0,
        max_retries=0,
        context_limit_tokens=8192,
        max_output_tokens=1024,
        safety_margin_tokens=256,
        estimated_chars_per_token=2.5,
        db_path=tmp_path / "agent.db",
        summary_threshold_turns=4,
        memory_recall_cap=3,
    )


@pytest.fixture
def store(tmp_path: Path) -> Iterator[Store]:
    store = Store(tmp_path / "test.db")
    apply_migrations(store)
    try:
        yield store
    finally:
        store.close()


@pytest.fixture
def core(
    config: AgentConfig,
    fake_client: FakeModelClient,
    store: Store,
    manifest: CharacterManifest,
) -> AgentCore:
    return AgentCore(config, fake_client, store, manifest)
