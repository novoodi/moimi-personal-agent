"""Keyless live weather adapter powered by Open-Meteo (no fail-open)."""

from __future__ import annotations

import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)


class OpenMeteoWeatherClient:
    """Fetches real daily weather forecasts from Open-Meteo without requiring an API key."""

    ENDPOINT = "https://api.open-meteo.com/v1/forecast"

    _AREA_COORDS: dict[str, tuple[float, float, str]] = {
        "여의도": (37.5219, 126.9245, "서울 여의도"),
        "강남": (37.4979, 127.0276, "서울 강남"),
        "연남": (37.5656, 126.9234, "서울 연남"),
        "홍대": (37.5563, 126.9237, "서울 홍대"),
        "성수": (37.5446, 127.0560, "서울 성수"),
        "종로": (37.5704, 126.9922, "서울 종로"),
        "익선동": (37.5743, 126.9896, "서울 익선동"),
        "신촌": (37.5551, 126.9369, "서울 신촌"),
        "잠실": (37.5133, 127.1001, "서울 잠실"),
        "판교": (37.3948, 127.1112, "성남 판교"),
        "수원": (37.2636, 127.0286, "수원"),
        "인천": (37.4563, 126.7052, "인천"),
        "부산": (35.1796, 129.0756, "부산"),
        "대구": (35.8714, 128.6014, "대구"),
        "대전": (36.3504, 127.3845, "대전"),
        "광주": (35.1595, 126.8526, "광주"),
        "제주": (33.4996, 126.5312, "제주"),
        "서울": (37.5665, 126.9780, "서울"),
    }

    @classmethod
    def resolve_coords(cls, city_or_area: str) -> tuple[float, float, str]:
        target = city_or_area.strip()
        for hint, coords in cls._AREA_COORDS.items():
            if hint in target:
                return coords
        return cls._AREA_COORDS["서울"]

    @staticmethod
    def _map_wmo_code(code: int) -> str:
        if code == 0:
            return "맑음"
        if code in (1, 2, 3):
            return "구름 많음"
        if code in (45, 48):
            return "안개"
        if code in (51, 53, 55, 56, 57):
            return "이슬비"
        if code in (61, 63, 66):
            return "비"
        if code in (65, 67, 80, 81, 82):
            return "호우"
        if code in (71, 73, 75, 77, 85, 86):
            return "눈"
        if code in (95, 96, 99):
            return "뇌우"
        return "흐림"

    @classmethod
    def fetch_daily(cls, city: str, date: str, timeout: float = 6.0) -> dict[str, Any] | None:
        lat, lon, matched_name = cls.resolve_coords(city)
        try:
            resp = httpx.get(
                cls.ENDPOINT,
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "daily": "weather_code,precipitation_probability_max,temperature_2m_max,temperature_2m_min",
                    "timezone": "Asia/Seoul",
                    "start_date": date,
                    "end_date": date,
                },
                timeout=timeout,
            )
            if resp.status_code != 200:
                logger.warning("Open-Meteo HTTP %s for %s %s", resp.status_code, matched_name, date)
                return None

            daily = resp.json().get("daily") or {}
            codes = daily.get("weather_code") or []
            probs = daily.get("precipitation_probability_max") or []
            t_max = daily.get("temperature_2m_max") or []
            t_min = daily.get("temperature_2m_min") or []
            if not codes or codes[0] is None:
                return None

            code = int(codes[0])
            condition = cls._map_wmo_code(code)
            rain_prob = int(probs[0]) if probs and probs[0] is not None else 0
            temp_min = float(t_min[0]) if t_min and t_min[0] is not None else 0.0
            temp_max = float(t_max[0]) if t_max and t_max[0] is not None else 0.0

            return {
                "source_id": f"weather:openmeteo:{date}",
                "provider": "open-meteo",
                "city": matched_name,
                "date": date,
                "condition": condition,
                "rain_prob": rain_prob,
                "temp_min": temp_min,
                "temp_max": temp_max,
                "summary": f"{matched_name} {date} {condition} (강수확률 {rain_prob}%, {temp_min:.0f}~{temp_max:.0f}°C)",
            }
        except Exception as exc:
            logger.warning("Open-Meteo fetch failed for %s %s: %s", matched_name, date, exc)
            return None
