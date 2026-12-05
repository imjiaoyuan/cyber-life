"""Config loading: fail-fast on every missing or invalid value, all at once."""

import pytest

from agent.config import AgentConfig, ConfigError, load_config


def base_env(tmp_path):
    return {
        "CYBERLIFE_DB": str(tmp_path / "agent.db"),
        "DEEPSEEK_API_KEY": "test-key",
        "DEEPSEEK_BASE_URL": "https://api.deepseek.com",
        "DEEPSEEK_MODEL": "deepseek-chat",
        "CYBERLIFE_CONTEXT_TOKENS": "8192",
        "CYBERLIFE_MAX_OUTPUT_TOKENS": "1024",
        "CYBERLIFE_SUMMARY_THRESHOLD_TURNS": "4",
        "CYBERLIFE_MEMORY_RECALL_CAP": "5",
    }


def test_missing_required_values_all_collected(tmp_path):
    with pytest.raises(ConfigError) as excinfo:
        load_config({})
    message = str(excinfo.value)
    for name in (
        "CYBERLIFE_DB",
        "DEEPSEEK_API_KEY",
        "DEEPSEEK_BASE_URL",
        "DEEPSEEK_MODEL",
        "CYBERLIFE_CONTEXT_TOKENS",
        "CYBERLIFE_MAX_OUTPUT_TOKENS",
        "CYBERLIFE_SUMMARY_THRESHOLD_TURNS",
        "CYBERLIFE_MEMORY_RECALL_CAP",
    ):
        assert name in message


def test_invalid_numeric_value_is_collected_with_name(tmp_path):
    env = base_env(tmp_path)
    env["CYBERLIFE_CONTEXT_TOKENS"] = "abc"
    with pytest.raises(ConfigError) as excinfo:
        load_config(env)
    assert "CYBERLIFE_CONTEXT_TOKENS" in str(excinfo.value)


def test_valid_env_builds_config_with_documented_defaults(tmp_path):
    config = load_config(base_env(tmp_path))
    assert config.api_key == "test-key"
    assert config.model == "deepseek-chat"
    assert config.db_path.name == "agent.db"
    assert config.request_timeout_s == 60.0
    assert config.max_retries == 2
    assert config.safety_margin_tokens == 1024
    assert config.estimated_chars_per_token == 2.5


def test_optional_overrides_are_applied(tmp_path):
    env = base_env(tmp_path)
    env["CYBERLIFE_REQUEST_TIMEOUT_S"] = "12.5"
    env["CYBERLIFE_MAX_RETRIES"] = "0"
    config = load_config(env)
    assert config.request_timeout_s == 12.5
    assert config.max_retries == 0


def test_negative_retries_rejected(tmp_path):
    env = base_env(tmp_path)
    env["CYBERLIFE_MAX_RETRIES"] = "-1"
    with pytest.raises(ConfigError) as excinfo:
        load_config(env)
    assert "CYBERLIFE_MAX_RETRIES" in str(excinfo.value)


def test_output_budget_must_fit_context(tmp_path):
    env = base_env(tmp_path)
    env["CYBERLIFE_MAX_OUTPUT_TOKENS"] = "9999"
    with pytest.raises(ConfigError) as excinfo:
        load_config(env)
    assert "CYBERLIFE_MAX_OUTPUT_TOKENS" in str(excinfo.value)


def test_safety_margin_must_be_below_context(tmp_path):
    env = base_env(tmp_path)
    env["CYBERLIFE_SAFETY_MARGIN_TOKENS"] = "8192"
    with pytest.raises(ConfigError) as excinfo:
        load_config(env)
    assert "CYBERLIFE_SAFETY_MARGIN_TOKENS" in str(excinfo.value)


def test_multiple_problems_reported_together(tmp_path):
    env = base_env(tmp_path)
    env["DEEPSEEK_API_KEY"] = ""
    env["CYBERLIFE_MAX_OUTPUT_TOKENS"] = "9999"
    with pytest.raises(ConfigError) as excinfo:
        load_config(env)
    message = str(excinfo.value)
    assert "DEEPSEEK_API_KEY" in message
    assert "CYBERLIFE_MAX_OUTPUT_TOKENS" in message


def test_direct_construction_is_typed(tmp_path):
    config = AgentConfig(
        api_key="k",
        base_url="http://127.0.0.1:9",
        model="m",
        context_limit_tokens=100,
        max_output_tokens=50,
        db_path=tmp_path / "db.sqlite3",
        summary_threshold_turns=4,
        memory_recall_cap=3,
    )
    assert config.max_output_tokens == 50
