"""Offline compatibility checks for imported drafts, not historical review or release approval."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agent import AgentConfig, AgentCore, CharacterMismatch
from agent.characters import load_release
from agent.retrieval import select_evidence
from agent.store import Store
from api.app import create_app
from conftest import FakeModelClient

ROOT = Path(__file__).resolve().parents[2]
CHARACTERS = (
    "adam-smith",
    "mary-wollstonecraft",
    "frederick-douglass",
)


@pytest.mark.parametrize("character_id", CHARACTERS)
def test_handoff_manifest_loads_with_its_pinned_identity(character_id: str) -> None:
    manifest = load_release(ROOT / "characters" / character_id)
    assert manifest.character_id == character_id
    assert manifest.persona_version == "0.1.0"
    assert manifest.schema_version == 2
    assert manifest.knowledge_boundary


@pytest.mark.parametrize("character_id", CHARACTERS)
def test_handoff_claims_have_local_pending_cards(character_id: str) -> None:
    manifest = load_release(ROOT / "characters" / character_id)
    research = ROOT / "research" / character_id
    claims = {claim.claim_id for claim in manifest.evidence_index}
    assert claims
    for section in manifest.persona_sections:
        assert section.claim_ids
        assert set(section.claim_ids) <= claims
    for claim_id in claims:
        card = (research / "evidence" / f"{claim_id}.md").read_text(encoding="utf-8")
        assert f"`person_id` 为 `{character_id}`" in card
        assert "`review_status` 为 pending" in card
    report = (research / "review-report.md").read_text(encoding="utf-8")
    assert "状态为草稿" in report
    for name in ("scope.md", "sources.md", "persona-draft.md"):
        assert (research / name).is_file()


@pytest.mark.parametrize(
    ("character_id", "query", "expected"),
    [
        ("adam-smith", "工资谈判中，雇主比较容易联合吗？", "as-03"),
        ("mary-wollstonecraft", "五至九岁的学校应免费吗？", "mw-03"),
        ("frederick-douglass", "独立日的自由与被奴役的人现实有什么落差？", "fd-02"),
    ],
)
def test_handoff_index_supports_keyword_retrieval(
    character_id: str, query: str, expected: str
) -> None:
    manifest = load_release(ROOT / "characters" / character_id)
    hits = select_evidence(manifest.evidence_index, query)
    assert hits[0].claim_id == expected


@pytest.mark.parametrize("character_id", CHARACTERS)
def test_handoff_draft_can_be_explicitly_injected_into_http(
    character_id: str, config: AgentConfig, fake_client: FakeModelClient
) -> None:
    fake_client.responses = ("【模拟观点】这是接口联调用的脚本回复，不是人物评测。",)
    app = create_app(
        config=config, client=fake_client, release_dir=ROOT / "characters" / character_id
    )
    try:
        with TestClient(app, base_url="http://localhost", client=("127.0.0.1", 50000)) as http:
            assert http.get("/api/v1/health").json()["character_id"] == character_id
            character = http.get("/api/v1/character").json()
            assert character["character_id"] == character_id
            assert character["persona_version"] == "0.1.0"
            assert "LOADED CHARACTER" in http.get("/").text
            topic = {
                "title": "人工编写的虚拟培训讨论",
                "url": "https://example.com/synthetic-training",
                "content_type": "other",
                "author": "integration fixture",
                "retrieved_at": "2026-12-05T08:00:00+00:00",
                "text": "以下为虚拟测试条件，不是现实新闻：公司培训只接受工龄满五年的人。",
                "authorized": True,
            }
            created = http.post("/api/v1/sessions", json={"user_id": "test-user", "topic": topic})
            assert created.status_code == 201
            session_id = created.json()["session_id"]
            response = http.post(
                f"/api/v1/sessions/{session_id}/chat",
                json={"user_id": "test-user", "text": "根据材料，你会先追问什么？"},
            )
            assert response.status_code == 200
            citations = set(response.json()["citations"])
            topic_citation = f"topic:{topic['url']}"
            assert topic_citation in citations
            assert citations - {topic_citation} <= {
                claim["claim_id"] for claim in character["evidence_index"]
            }
            messages = fake_client.calls[-1]["messages"]
            assert character["display_name"] in messages[0].content
            assert "topic:" in messages[1].content
            assert topic["text"] in messages[1].content
            turns = http.get(
                f"/api/v1/sessions/{session_id}/turns", params={"user_id": "test-user"}
            )
            assert [turn["role"] for turn in turns.json()] == ["user", "assistant"]
    finally:
        app.state.store.close()


@pytest.mark.parametrize("character_id", CHARACTERS)
def test_handoff_character_change_does_not_reuse_another_personas_session(
    character_id: str, config: AgentConfig, fake_client: FakeModelClient, tmp_path: Path
) -> None:
    other_id = CHARACTERS[(CHARACTERS.index(character_id) + 1) % len(CHARACTERS)]
    store = Store(tmp_path / "handoff.db")
    try:
        first = AgentCore(
            config, fake_client, store, load_release(ROOT / "characters" / character_id)
        )
        session = first.create_session("test-user")
        other = AgentCore(config, fake_client, store, load_release(ROOT / "characters" / other_id))
        with pytest.raises(CharacterMismatch):
            other.chat(session.session_id, "test-user", "请继续上一位人物的讨论。")
        assert fake_client.calls == []
    finally:
        store.close()
