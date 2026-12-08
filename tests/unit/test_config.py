"""Unit tests for multi-provider Settings detection and model resolution."""

from __future__ import annotations

from moimi_agent.config import Settings


def test_resolved_llm_mode_auto_priority_and_override() -> None:
    empty = Settings()
    assert empty.resolved_llm_mode() == "scripted"

    gemini = Settings(gemini_api_key="AQ.Ab" + "x" * 40)
    assert gemini.resolved_llm_mode() == "gemini"
    assert gemini.active_api_key("gemini") == gemini.gemini_api_key

    anthropic = Settings(anthropic_api_key="sk-ant-" + "a" * 24)
    assert anthropic.resolved_llm_mode() == "anthropic"
    assert anthropic.active_api_key("anthropic") == anthropic.anthropic_api_key

    openai = Settings(openai_api_key="sk-" + "b" * 24)
    assert openai.resolved_llm_mode() == "openai"
    assert openai.active_api_key("openai") == openai.openai_api_key

    both = Settings(
        gemini_api_key="AIza" + "x" * 35,
        anthropic_api_key="sk-ant-" + "a" * 24,
        openai_api_key="sk-" + "b" * 24,
    )
    assert both.resolved_llm_mode() == "gemini"
    assert both.resolved_llm_mode("anthropic") == "anthropic"
    assert both.resolved_llm_mode("openai") == "openai"
    assert both.resolved_llm_mode("scripted") == "scripted"


def test_resolved_models_matches_provider_and_overrides() -> None:
    # Default low_end/high_end are Gemini strings, so Anthropic/OpenAI should swap safely.
    anthropic = Settings(anthropic_api_key="sk-ant-" + "a" * 24)
    low, high = anthropic.resolved_models("anthropic")
    assert low.startswith("anthropic:")
    assert high.startswith("anthropic:")

    openai = Settings(openai_api_key="sk-" + "b" * 24)
    low_o, high_o = openai.resolved_models("openai")
    assert low_o.startswith("openai:")
    assert high_o.startswith("openai:")

    # Explicit matching custom models are preserved
    custom_anth = Settings(
        anthropic_api_key="sk-ant-" + "a" * 24,
        low_end_model="anthropic:claude-haiku-custom",
        high_end_model="anthropic:claude-sonnet-custom",
    )
    assert custom_anth.resolved_models("anthropic") == (
        "anthropic:claude-haiku-custom",
        "anthropic:claude-sonnet-custom",
    )

    assert anthropic.resolved_models("scripted") == (
        "moimi-scripted-router",
        "moimi-scripted-deep-agent",
    )
