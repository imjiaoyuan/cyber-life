"""Persona prefix: deterministic composition with safety rules outranking persona."""

from agent.persona import PERSONA_TEMPLATE_VERSION, PersonaPrefix, compose_prefix


def test_prefix_is_deterministic(manifest):
    a = compose_prefix(manifest, safety_rules=("规则甲", "规则乙"))
    b = compose_prefix(manifest, safety_rules=("规则甲", "规则乙"))
    assert a.text == b.text
    assert a == b


def test_prefix_layout_and_order(manifest):
    prefix = compose_prefix(manifest, safety_rules=("规则甲", "规则乙"))
    lines = prefix.text.splitlines()
    assert lines[0] == "规则甲"
    assert lines[1] == "规则乙"
    identity = lines[2]
    assert "苏轼" in identity
    assert "zh-CN" in identity
    assert "晚年年间的苏轼" in identity
    assert lines[3] == "不知道苏轼去世之后的事情。"
    assert "【身份】苏轼是北宋文人。" in prefix.text
    assert "【语气】语气温和而直接。" in prefix.text
    # Sections stay in manifest order.
    assert prefix.text.index("【身份】") < prefix.text.index("【语气】")


def test_prefix_metadata(manifest):
    prefix = compose_prefix(manifest, safety_rules=())
    assert isinstance(prefix, PersonaPrefix)
    assert prefix.character_id == "su-shi"
    assert prefix.persona_version == "1"
    assert prefix.template_version == PERSONA_TEMPLATE_VERSION == "1"


def test_prefix_carries_no_timestamp_like_content(manifest):
    prefix = compose_prefix(manifest, safety_rules=("规则甲",))
    assert "2026" not in prefix.text
    assert "T00:00:00" not in prefix.text
