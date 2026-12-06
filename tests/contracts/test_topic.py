"""Contract tests for the shared TopicMaterial snapshot."""

from typing import Any

import pytest
from pydantic import ValidationError

from contracts.topic import TopicMaterial


def payload(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "title": "苏轼在杭州",
        "url": "https://example.com/topic",
        "content_type": "question",
        "author": None,
        "retrieved_at": "2026-06-01T08:00:00+00:00",
        "text": "这是一段获准使用的话题摘要。",
        "authorized": True,
    }
    data.update(overrides)
    return data


def topic(**overrides: Any) -> TopicMaterial:
    return TopicMaterial.model_validate(payload(**overrides))


def test_question_topic_without_author_is_valid() -> None:
    parsed = topic()
    assert parsed.content_type == "question"
    assert parsed.author is None
    assert parsed.authorized is True


def test_answer_topic_requires_author() -> None:
    with pytest.raises(ValidationError, match="author is required"):
        topic(content_type="answer")


def test_authorized_false_is_rejected() -> None:
    with pytest.raises(ValidationError, match="authorized must be true"):
        topic(authorized=False)


def test_authorization_rejects_coerced_values() -> None:
    for value in (1, 0, "true", "1"):
        with pytest.raises(ValidationError):
            topic(authorized=value)


def test_authorization_is_not_implicit() -> None:
    data = payload()
    del data["authorized"]
    with pytest.raises(ValidationError, match="authorized"):
        TopicMaterial.model_validate(data)


@pytest.mark.parametrize("url", ["ftp://example.com/x", "/relative", "https://"])
def test_url_must_be_absolute_http_or_https(url: str) -> None:
    with pytest.raises(ValidationError, match="http/https"):
        topic(url=url)


def test_retrieved_at_must_be_timezone_aware() -> None:
    with pytest.raises(ValidationError, match="timezone-aware"):
        topic(retrieved_at="2026-06-01T08:00:00")


def test_retrieved_at_accepts_the_ui_z_suffix() -> None:
    assert topic(retrieved_at="2026-06-01T08:00:00Z").retrieved_at.endswith("Z")


def test_invalid_content_type_is_rejected() -> None:
    with pytest.raises(ValidationError):
        topic(content_type="video")


def test_limits_match_the_ui_contract() -> None:
    assert topic(title="题" * 300).title == "题" * 300
    assert topic(author="作" * 300, content_type="answer").author == "作" * 300
    assert topic(url="https://e.com/" + "a" * 1980).url.startswith("https://e.com/")
    assert topic(text="文" * 20000).text == "文" * 20000
    with pytest.raises(ValidationError):
        topic(title="题" * 301)
    with pytest.raises(ValidationError):
        topic(text="文" * 20001)


def test_blank_title_or_text_is_rejected() -> None:
    with pytest.raises(ValidationError, match="must not be blank"):
        topic(title="   ")
    with pytest.raises(ValidationError, match="must not be blank"):
        topic(text="\n\t")


def test_unknown_fields_are_rejected() -> None:
    with pytest.raises(ValidationError):
        topic(unknown="x")


def test_topic_is_frozen() -> None:
    parsed = topic()
    with pytest.raises(ValidationError):
        parsed.title = "changed"
