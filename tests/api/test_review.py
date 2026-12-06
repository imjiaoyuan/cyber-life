"""Reviewer access and spend limits using disposable data and an offline model."""

import hashlib
import json
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agent import AgentConfig
from agent.characters import ReleaseError
from api.app import create_app
from conftest import FakeModelClient

ALICE = ("alice", "fixture-only-alice-secret-1234")
BOB = ("bob", "fixture-only-bob-secret-5678")
ACTOR = "reviewer:alice"


def _enable_review(monkeypatch: pytest.MonkeyPatch, release: Path) -> None:
    digest = hashlib.sha256((release / "manifest.json").read_bytes()).hexdigest()
    monkeypatch.setenv("CYBERLIFE_REVIEW_ACCOUNTS", json.dumps(dict((ALICE, BOB))))
    monkeypatch.setenv("CYBERLIFE_REVIEW_MANIFEST_SHA256", digest)
    monkeypatch.setenv("CYBERLIFE_REVIEW_ACCOUNT_CALLS", "2")
    monkeypatch.setenv("CYBERLIFE_REVIEW_TOTAL_CALLS", "3")


@pytest.fixture
def reviewer(
    config: AgentConfig,
    fake_client: FakeModelClient,
    make_release: Callable[[], Path],
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TestClient]:
    release = make_release()
    _enable_review(monkeypatch, release)
    app = create_app(config=config, client=fake_client, release_dir=release)
    try:
        with TestClient(app, base_url="https://demo.example.test") as http:
            yield http
    finally:
        app.state.store.close()


def _create(http: TestClient, auth: tuple[str, str]) -> str:
    user_id = f"reviewer:{auth[0]}"
    response = http.post("/api/v1/sessions", json={"user_id": user_id}, auth=auth)
    assert response.status_code == 201
    assert response.json()["user_id"] == user_id
    return f"/api/v1/sessions/{response.json()['session_id']}"


def test_review_requires_https_and_valid_credentials(reviewer: TestClient) -> None:
    unauthorized = reviewer.get("/")
    assert unauthorized.status_code == 401
    assert unauthorized.headers["www-authenticate"].startswith("Basic ")
    assert reviewer.get("/api/v1/viewer", auth=("alice", "invalid")).status_code == 401
    assert reviewer.get("http://demo.example.test/", auth=ALICE).status_code == 403
    assert reviewer.get("/api/v1/viewer", auth=ALICE).json() == {"user_id": ACTOR}
    assert reviewer.get("/static/reviewer-topic.json", auth=ALICE).status_code == 200


def test_review_sessions_and_memory_stay_with_authenticated_owner(
    reviewer: TestClient, fake_client: FakeModelClient
) -> None:
    session = _create(reviewer, ALICE)
    own_turn = reviewer.post(
        f"{session}/chat", auth=ALICE, json={"user_id": ACTOR, "text": "请记住我喜欢龙井茶。"}
    )
    assert own_turn.status_code == 200
    candidate = own_turn.json()["memory_candidates"][0]["memory_id"]
    assert (
        reviewer.get(f"{session}/turns", params={"user_id": ACTOR}, auth=ALICE).status_code == 200
    )
    assert reviewer.get(f"{session}/turns", params={"user_id": ACTOR}, auth=BOB).status_code == 403
    assert (
        reviewer.get(f"{session}/turns", params={"user_id": "reviewer:bob"}, auth=BOB).status_code
        == 403
    )
    assert reviewer.get(f"/api/v1/users/{ACTOR}/memories", auth=BOB).status_code == 403
    assert reviewer.get("/api/v1/users/reviewer:bob/memories", auth=BOB).json() == []
    assert (
        reviewer.post(
            f"/api/v1/memories/{candidate}/confirm", auth=BOB, json={"user_id": "reviewer:bob"}
        ).status_code
        == 403
    )
    assert len(fake_client.calls) == 1


def test_review_rejects_cross_origin_changes(reviewer: TestClient) -> None:
    denied = reviewer.post(
        "/api/v1/sessions",
        auth=ALICE,
        headers={"Origin": "https://other.example.test"},
        json={"user_id": ACTOR},
    )
    assert denied.status_code == 403


def test_review_counts_model_calls_per_account_and_for_the_service(
    reviewer: TestClient, fake_client: FakeModelClient
) -> None:
    for auth, expected in ((ALICE, (200, 200, 429)), (BOB, (200, 429))):
        session = _create(reviewer, auth)
        statuses = [
            reviewer.post(
                f"{session}/chat",
                auth=auth,
                json={"user_id": f"reviewer:{auth[0]}", "text": "你好"},
            ).status_code
            for _ in expected
        ]
        assert tuple(statuses) == expected
    assert len(fake_client.calls) == 3


def test_local_mode_only_accepts_loopback(
    config: AgentConfig, fake_client: FakeModelClient, make_release: Callable[[], Path]
) -> None:
    app = create_app(config=config, client=fake_client, release_dir=make_release())
    try:
        with TestClient(app, base_url="http://localhost") as external:
            assert external.get("/").status_code == 403
        with TestClient(app, base_url="http://localhost", client=("127.0.0.1", 50000)) as local:
            assert local.get("/api/v1/viewer").json() == {"user_id": None}
            assert local.get("http://demo.example.test/").status_code == 403
    finally:
        app.state.store.close()


def test_review_rejects_a_different_manifest_even_if_persona_checksum_still_matches(
    config: AgentConfig,
    fake_client: FakeModelClient,
    make_release: Callable[[], Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    release = make_release()
    _enable_review(monkeypatch, release)
    path = release / "manifest.json"
    manifest = json.loads(path.read_bytes())
    manifest["evidence_index"][0]["source_ref"] = "abc"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ReleaseError, match="does not match the approved reviewer release"):
        create_app(config=config, client=fake_client, release_dir=release)


def test_smith_review_demo_carries_the_changed_premise_into_the_second_turn(
    config: AgentConfig, fake_client: FakeModelClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    release = Path(__file__).resolve().parents[2] / "characters" / "adam-smith"
    _enable_review(monkeypatch, release)
    fake_client.responses = ("【模拟观点】先考察学习机会。", "【模拟观点】带薪改变了参与成本。")
    app = create_app(config=config, client=fake_client, release_dir=release)
    try:
        with TestClient(app, base_url="https://demo.example.test") as http:
            sample_path = "/static/reviewer-topic.json"
            sample = http.get(sample_path, auth=ALICE).json()
            opened = http.post(
                "/api/v1/sessions",
                auth=ALICE,
                json={
                    "user_id": ACTOR,
                    "topic": {
                        **sample,
                        "content_type": "other",
                        "authorized": True,
                        "retrieved_at": "2026-12-07T08:00:00+08:00",
                        "url": f"https://demo.example.test{sample_path}",
                    },
                },
            )
            assert opened.status_code == 201
            session = f"/api/v1/sessions/{opened.json()['session_id']}"
            for text in ("分工和教育会怎样影响新人的学习机会？", "后来公司愿意安排带薪培训。"):
                answer = http.post(
                    f"{session}/chat", auth=ALICE, json={"user_id": ACTOR, "text": text}
                )
                assert answer.status_code == 200
                assert answer.json()["answer"].startswith("【模拟观点】")
                assert f"topic:https://demo.example.test{sample_path}" in answer.json()["citations"]
            history = http.get(f"{session}/turns", params={"user_id": ACTOR}, auth=ALICE).json()
            assert len(history) == 4
            assert "as-04" in history[1]["citations"]
            first, second = [call["messages"] for call in fake_client.calls]
            assert first[0] == second[0]
            assert "亚当·斯密" in second[0].content
            assert "后来公司愿意安排带薪培训。" == second[-1].content
            assert any(message.content == "【模拟观点】先考察学习机会。" for message in second)
    finally:
        app.state.store.close()
