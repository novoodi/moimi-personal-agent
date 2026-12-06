"""Gate 5a: Guardrail Place Existence Verification (OPEN / CLOSED / UNKNOWN).

Faithful Python port of Moimi existing assets:
  - origin/master:app/src/main/java/com/navoodi/morimi/service/GuardrailService.kt
  - origin/master:app/src/main/java/com/navoodi/morimi/service/KakaoLocalService.kt

Eliminates fail-open behavior: missing keys, HTTP errors, or missing catalog entries
return UNKNOWN rather than pretending a place is OPEN. Only CLOSED triggers retry.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Literal

import httpx

from moimi_agent.gates.schemas import PlaceCandidate

logger = logging.getLogger(__name__)

PlaceStatus = Literal["OPEN", "CLOSED", "UNKNOWN"]
MAX_CANDIDATES = 5


@dataclass(frozen=True)
class PlaceVerification:
    name: str
    status: PlaceStatus


@dataclass(frozen=True)
class GuardrailResult:
    passed: bool
    verified_places: list[PlaceVerification] = field(default_factory=list)
    updated_candidates: list[PlaceCandidate] = field(default_factory=list)
    feedback_for_retry: str = ""


class GuardrailService:
    KAKAO_ENDPOINT = "https://dapi.kakao.com/v2/local/search/keyword.json"

    @classmethod
    def check_place_status(
        cls,
        place_name: str,
        place_catalog: dict[str, dict[str, Any]] | None = None,
        mode: Literal["fixture", "live"] = "fixture",
        kakao_api_key: str = "",
    ) -> PlaceStatus:
        name = place_name.strip()
        if not name:
            return "UNKNOWN"

        # Fixture lookup first when in fixture mode
        if mode == "fixture" or not kakao_api_key.strip():
            catalog = place_catalog or {}
            # Exact or partial match in catalog
            if name in catalog:
                status = str(catalog[name].get("status", "UNKNOWN")).upper()
                return status if status in ("OPEN", "CLOSED", "UNKNOWN") else "UNKNOWN"
            for key, info in catalog.items():
                if name in key or key in name:
                    status = str(info.get("status", "UNKNOWN")).upper()
                    return status if status in ("OPEN", "CLOSED", "UNKNOWN") else "UNKNOWN"
            # Missing in catalog -> UNKNOWN (never fail-open)
            return "UNKNOWN"

        # Live Kakao Local REST API lookup
        try:
            resp = httpx.get(
                cls.KAKAO_ENDPOINT,
                params={"query": name, "size": 3},
                headers={"Authorization": f"KakaoAK {kakao_api_key.strip()}"},
                timeout=8.0,
            )
            if resp.status_code != 200:
                logger.warning("Kakao API HTTP %s for %s", resp.status_code, name)
                return "UNKNOWN"
            docs = resp.json().get("documents", [])
            return "OPEN" if docs else "CLOSED"
        except Exception as exc:
            logger.warning("Kakao API error for %s: %s", name, exc)
            return "UNKNOWN"

    @classmethod
    def verify(
        cls,
        places: list[PlaceCandidate],
        place_catalog: dict[str, dict[str, Any]] | None = None,
        mode: Literal["fixture", "live"] = "fixture",
        kakao_api_key: str = "",
    ) -> GuardrailResult:
        trimmed = [p for p in places if 2 <= len(p.name.strip()) <= 40][:MAX_CANDIDATES]
        if not trimmed:
            return GuardrailResult(passed=True, verified_places=[], updated_candidates=[], feedback_for_retry="")

        verified: list[PlaceVerification] = []
        updated: list[PlaceCandidate] = []
        for p in trimmed:
            status = cls.check_place_status(
                p.name,
                place_catalog=place_catalog,
                mode=mode,
                kakao_api_key=kakao_api_key,
            )
            verified.append(PlaceVerification(name=p.name, status=status))
            updated.append(p.model_copy(update={"status": status}))

        closed = [v for v in verified if v.status == "CLOSED"]
        passed = len(closed) == 0
        feedback = ""
        if not passed:
            names = ", ".join(v.name for v in closed)
            feedback = (
                f"다음 장소는 현재 영업하지 않거나 폐업/미존재 상태(CLOSED)입니다: {names}. "
                "해당 장소를 반드시 제외하고 실제 영업 중(OPEN)인 대안 장소로 재추천하세요."
            )

        return GuardrailResult(
            passed=passed,
            verified_places=verified,
            updated_candidates=updated,
            feedback_for_retry=feedback,
        )
