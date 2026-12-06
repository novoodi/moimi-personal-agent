"""Configuration loader for Moimi Proactive Personal Agent."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ENV_PATH = PROJECT_ROOT / ".env"


@dataclass(frozen=True)
class Settings:
    llm_mode: Literal["auto", "gemini", "scripted"] = "auto"
    gemini_api_key: str = ""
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

    @property
    def has_valid_gemini_key(self) -> bool:
        key = self.gemini_api_key.strip()
        return key.startswith(("AIza", "AQ.")) and len(key) >= 30

    def resolved_llm_mode(self, override: str | None = None) -> Literal["gemini", "scripted"]:
        mode = (override or self.llm_mode).strip().lower()
        if mode == "gemini":
            return "gemini"
        if mode == "scripted":
            return "scripted"
        return "gemini" if self.has_valid_gemini_key else "scripted"


def load_settings(env_path: Path | None = None) -> Settings:
    target = env_path or DEFAULT_ENV_PATH
    if target.exists():
        load_dotenv(dotenv_path=target, override=False)

    llm_raw = os.getenv("LLM_MODE", "auto").strip().lower()
    llm_mode: Literal["auto", "gemini", "scripted"] = (
        llm_raw if llm_raw in ("auto", "gemini", "scripted") else "auto"
    )
    ds_raw = os.getenv("DATA_SOURCE_MODE", "fixture").strip().lower()
    data_source_mode: Literal["fixture", "live"] = (
        ds_raw if ds_raw in ("fixture", "live") else "fixture"
    )
    ls_tracing = os.getenv("LANGSMITH_TRACING", "false").strip().lower() in ("1", "true", "yes")

    return Settings(
        llm_mode=llm_mode,
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        low_end_model=os.getenv("LOW_END_MODEL", "google_genai:gemini-3.5-flash-lite").strip(),
        high_end_model=os.getenv("HIGH_END_MODEL", "google_genai:gemini-3.5-flash").strip(),
        data_source_mode=data_source_mode,
        weather_api_key=os.getenv("WEATHER_API_KEY", "").strip(),
        kakao_rest_api_key=os.getenv("KAKAO_REST_API_KEY", "").strip(),
        langsmith_tracing=ls_tracing,
        langsmith_api_key=os.getenv("LANGSMITH_API_KEY", "").strip(),
        langsmith_project=os.getenv("LANGSMITH_PROJECT", "moimi-personal-agent-2026").strip(),
    )
