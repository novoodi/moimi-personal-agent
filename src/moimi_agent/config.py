"""Configuration loader for Moimi Proactive Personal Agent."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ENV_PATH = PROJECT_ROOT / ".env"


_PROVIDER_DEFAULT_MODELS: dict[str, tuple[str, str]] = {
    "gemini": ("google_genai:gemini-3.5-flash-lite", "google_genai:gemini-3.5-flash"),
    "anthropic": ("anthropic:claude-3-5-haiku-latest", "anthropic:claude-3-5-sonnet-latest"),
    "openai": ("openai:gpt-4o-mini", "openai:gpt-4o"),
    "scripted": ("moimi-scripted-router", "moimi-scripted-deep-agent"),
}

_PROVIDER_PREFIXES: dict[str, tuple[str, ...]] = {
    "gemini": ("google_genai:", "gemini"),
    "anthropic": ("anthropic:", "claude"),
    "openai": ("openai:", "gpt-", "o1", "o3", "o4"),
}


@dataclass(frozen=True)
class Settings:
    llm_mode: Literal["auto", "gemini", "anthropic", "openai", "scripted"] = "auto"
    gemini_api_key: str = ""
    anthropic_api_key: str = ""
    openai_api_key: str = ""
    low_end_model: str = "google_genai:gemini-3.5-flash-lite"
    high_end_model: str = "google_genai:gemini-3.5-flash"
    data_source_mode: Literal["fixture", "live"] = "fixture"
    weather_api_key: str = ""
    kakao_rest_api_key: str = ""
    langsmith_tracing: bool = False
    langsmith_api_key: str = ""
    langsmith_project: str = "moimi-personal-agent-2026"
    max_verification_retries: int = 3
    max_input_chars: int = 12000
    max_llm_calls_per_event: int = 12
    public_beta_daily_llm_cap: int = 0
    public_beta_ip_rpm: int = 0
    google_oauth_client_id: str = ""
    google_oauth_client_secret: str = ""
    kakao_oauth_client_id: str = ""
    kakao_oauth_client_secret: str = ""

    @property
    def has_valid_gemini_key(self) -> bool:
        key = self.gemini_api_key.strip()
        return key.startswith(("AIza", "AQ.")) and len(key) >= 30

    @property
    def has_valid_anthropic_key(self) -> bool:
        key = self.anthropic_api_key.strip()
        return key.startswith("sk-ant-") and len(key) >= 20

    @property
    def has_valid_openai_key(self) -> bool:
        key = self.openai_api_key.strip()
        return key.startswith("sk-") and not key.startswith("sk-ant-") and len(key) >= 20

    def resolved_llm_mode(
        self, override: str | None = None
    ) -> Literal["gemini", "anthropic", "openai", "scripted"]:
        mode = (override or self.llm_mode).strip().lower()
        if mode in ("gemini", "anthropic", "openai", "scripted"):
            return mode  # type: ignore[return-value]
        if self.has_valid_gemini_key:
            return "gemini"
        if self.has_valid_anthropic_key:
            return "anthropic"
        if self.has_valid_openai_key:
            return "openai"
        return "scripted"

    def active_api_key(self, mode: str) -> str:
        if mode == "gemini":
            return self.gemini_api_key.strip()
        if mode == "anthropic":
            return self.anthropic_api_key.strip()
        if mode == "openai":
            return self.openai_api_key.strip()
        return ""

    def resolved_models(self, mode: str) -> tuple[str, str]:
        """Return (low_end_model, high_end_model) matching the resolved provider."""
        default_low, default_high = _PROVIDER_DEFAULT_MODELS.get(
            mode, _PROVIDER_DEFAULT_MODELS["scripted"]
        )
        if mode == "scripted":
            return default_low, default_high
        prefixes = _PROVIDER_PREFIXES.get(mode, ())
        low = self.low_end_model if self.low_end_model.lower().startswith(prefixes) else default_low
        high = self.high_end_model if self.high_end_model.lower().startswith(prefixes) else default_high
        return low, high


def load_settings(env_path: Path | None = None) -> Settings:
    target = env_path or DEFAULT_ENV_PATH
    if target.exists():
        load_dotenv(dotenv_path=target, override=False)

    llm_raw = os.getenv("LLM_MODE", "auto").strip().lower()
    llm_mode: Literal["auto", "gemini", "anthropic", "openai", "scripted"] = (
        llm_raw  # type: ignore[assignment]
        if llm_raw in ("auto", "gemini", "anthropic", "openai", "scripted")
        else "auto"
    )
    ds_raw = os.getenv("DATA_SOURCE_MODE", "fixture").strip().lower()
    data_source_mode: Literal["fixture", "live"] = (
        ds_raw if ds_raw in ("fixture", "live") else "fixture"
    )
    ls_tracing = os.getenv("LANGSMITH_TRACING", "false").strip().lower() in ("1", "true", "yes")
    gemini_key = (os.getenv("GEMINI_API_KEY", "") or os.getenv("GOOGLE_API_KEY", "")).strip()

    def _parse_int(name: str, default: int = 0) -> int:
        raw = os.getenv(name, "").strip()
        if not raw:
            return default
        try:
            return max(0, int(raw))
        except ValueError:
            return default

    return Settings(
        llm_mode=llm_mode,
        gemini_api_key=gemini_key,
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY", "").strip(),
        openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        low_end_model=os.getenv("LOW_END_MODEL", "google_genai:gemini-3.5-flash-lite").strip(),
        high_end_model=os.getenv("HIGH_END_MODEL", "google_genai:gemini-3.5-flash").strip(),
        data_source_mode=data_source_mode,
        weather_api_key=os.getenv("WEATHER_API_KEY", "").strip(),
        kakao_rest_api_key=os.getenv("KAKAO_REST_API_KEY", "").strip(),
        langsmith_tracing=ls_tracing,
        langsmith_api_key=os.getenv("LANGSMITH_API_KEY", "").strip(),
        langsmith_project=os.getenv("LANGSMITH_PROJECT", "moimi-personal-agent-2026").strip(),
        public_beta_daily_llm_cap=_parse_int("PUBLIC_BETA_DAILY_LLM_CAP", 0),
        public_beta_ip_rpm=_parse_int("PUBLIC_BETA_IP_RPM", 0),
        google_oauth_client_id=os.getenv("GOOGLE_CLIENT_ID", "").strip(),
        google_oauth_client_secret=os.getenv("GOOGLE_CLIENT_SECRET", "").strip(),
        kakao_oauth_client_id=os.getenv("KAKAO_CLIENT_ID", "").strip(),
        kakao_oauth_client_secret=os.getenv("KAKAO_CLIENT_SECRET", "").strip(),
    )
