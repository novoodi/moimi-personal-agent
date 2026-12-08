"""Wallet-protection rate limit and daily live-LLM budget guard for public beta."""

from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException

_KST = timezone(timedelta(hours=9))


class PublicBetaGuard:
    """Protects public beta deployments against abuse and runaway LLM API costs."""

    def __init__(self, daily_llm_cap: int = 0, ip_rpm: int = 0) -> None:
        self.daily_llm_cap = max(0, int(daily_llm_cap))
        self.ip_rpm = max(0, int(ip_rpm))
        self._lock = threading.Lock()
        self._current_day = self._today_kst()
        self._daily_llm_used = 0
        self._ip_hits: dict[str, list[float]] = {}

    @staticmethod
    def _today_kst() -> str:
        return datetime.now(_KST).strftime("%Y-%m-%d")

    def _roll_day_if_needed(self) -> None:
        today = self._today_kst()
        if today != self._current_day:
            self._current_day = today
            self._daily_llm_used = 0

    def check_ip_rate_limit(self, client_ip: str) -> None:
        if self.ip_rpm <= 0:
            return
        now = time.monotonic()
        cutoff = now - 60.0
        with self._lock:
            hits = [t for t in self._ip_hits.get(client_ip, []) if t > cutoff]
            if len(hits) >= self.ip_rpm:
                self._ip_hits[client_ip] = hits
                raise HTTPException(
                    status_code=429,
                    detail=f"공개 베타 분당 요청 한도({self.ip_rpm}회/분)를 초과했습니다. 잠시 후 다시 시도해 주세요.",
                )
            hits.append(now)
            self._ip_hits[client_ip] = hits

    def apply_daily_cap(
        self,
        requested_mode: str | None,
        resolved_default_mode: str,
    ) -> str | None:
        if self.daily_llm_cap <= 0:
            return requested_mode
        effective = (requested_mode or resolved_default_mode).strip().lower()
        if effective == "scripted":
            return requested_mode
        with self._lock:
            self._roll_day_if_needed()
            if self._daily_llm_used >= self.daily_llm_cap:
                return "scripted"
        return requested_mode

    def record_usage(self, llm_mode_used: str, llm_call_count: int) -> None:
        if llm_mode_used == "scripted" or llm_call_count <= 0:
            return
        with self._lock:
            self._roll_day_if_needed()
            self._daily_llm_used += int(llm_call_count)

    def stats(self) -> dict[str, Any]:
        with self._lock:
            self._roll_day_if_needed()
            return {
                "date": self._current_day,
                "daily_llm_used": self._daily_llm_used,
                "daily_llm_cap": self.daily_llm_cap,
                "ip_rpm": self.ip_rpm,
            }
