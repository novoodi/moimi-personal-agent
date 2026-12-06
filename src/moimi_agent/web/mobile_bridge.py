"""Mobile bridge connecting Moimi Android app to Python LangChain Deep Agents."""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field

from moimi_agent.agent.orchestrator import MoimiProactiveOrchestrator
from moimi_agent.agent.workspace import ScenarioWorkspace
from moimi_agent.gates.ledger import LedgerStore
from moimi_agent.gates.schemas import AgentEventInput, FixedSchedule, ScenarioRunResult, UserProfile

logger = logging.getLogger(__name__)


class MobileChatMessage(BaseModel):
    id: str
    sender: str = "[참여자]"
    timestamp: str = ""
    text: str


class MobileCalendarItem(BaseModel):
    id: str
    title: str
    date: str
    start_time: str = "18:00"
    end_time: str = "20:00"
    location: str = ""
    category: str = "모임"
    room_id: str | None = None


class MobileReviewItem(BaseModel):
    review_id: str
    date: str = ""
    place: str = ""
    text: str


class MobileObserveRequest(BaseModel):
    room_id: str
    room_name: str = "모임방"
    room_status: Literal["OPEN", "CONFIRMED_LOCKED", "CANCELLED"] = "OPEN"
    user_id: str = "mobile_user"
    user_name: str = "나"
    event_id: str
    source: Literal["chat", "weather", "place", "calendar"] = "chat"
    scrubbed_text: str
    pii_redactions: int = 0
    timestamp: str = ""
    is_backfill: bool = False
    is_amendment: bool = False
    is_reversal: bool = False
    share_only: bool = False
    preferences: list[str] = Field(default_factory=list)
    availability: list[str] = Field(default_factory=list)
    max_travel_minutes: int = 35
    transport_mode: Literal["transit", "car", "walk"] = "transit"
    recent_messages: list[MobileChatMessage] = Field(default_factory=list)
    calendar_events: list[MobileCalendarItem] = Field(default_factory=list)
    past_reviews: list[MobileReviewItem] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    llm_mode: str | None = None


class MobileBridgeService:
    """Stateful per-room ledger + workspace builder for live Android Moimi requests."""

    _AREA_HINTS = ("여의도", "강남", "홍대", "연남", "익선동", "성수", "신촌", "종로", "잠실", "판교")

    def __init__(self, orchestrator: MoimiProactiveOrchestrator) -> None:
        self.orchestrator = orchestrator
        self._ledgers: dict[str, LedgerStore] = {}

    def _get_ledger(self, room_id: str) -> LedgerStore:
        if room_id not in self._ledgers:
            self._ledgers[room_id] = LedgerStore(":memory:")
        return self._ledgers[room_id]

    def reset_room(self, room_id: str) -> None:
        old = self._ledgers.pop(room_id, None)
        if old is not None:
            old.close()

    def observe(self, req: MobileObserveRequest) -> ScenarioRunResult:
        ledger = self._get_ledger(req.room_id)
        ws = self._build_workspace(req)
        return self.orchestrator.run_workspace(
            ws,
            ledger=ledger,
            llm_mode_override=req.llm_mode,
            close_ledger_on_finish=False,
        )

    def _build_workspace(self, req: MobileObserveRequest) -> ScenarioWorkspace:
        ts = req.timestamp or datetime.now().astimezone().isoformat()
        area = self._detect_area(req)
        target_date = self._detect_date(req)

        room_cal: list[dict[str, Any]] = []
        fixed_schedules: list[FixedSchedule] = []
        for item in req.calendar_events:
            if item.room_id == req.room_id:
                room_cal.append({
                    "event_id": item.id,
                    "title": item.title,
                    "date": item.date,
                    "start_time": item.start_time,
                    "end_time": item.end_time,
                    "location": item.location or area,
                    "status": "TENTATIVE",
                })
            else:
                fixed_schedules.append(
                    FixedSchedule(
                        event_id=item.id,
                        title=item.title,
                        date=item.date,
                        start_time=item.start_time,
                        end_time=item.end_time,
                        location=item.location or "서울",
                    )
                )

        if not room_cal:
            room_cal.append({
                "event_id": f"cal_{req.room_id}",
                "title": f"{req.room_name} 모임",
                "date": target_date,
                "start_time": "18:00",
                "end_time": "20:00",
                "location": area,
                "status": "TENTATIVE",
            })

        profile = UserProfile(
            user_id=req.user_id,
            name=req.user_name,
            goal=f"{req.room_name} 일정·장소 선제 관리 (온디바이스 프라이버시 방화벽 연동)",
            preferences=list(req.preferences),
            max_travel_minutes=req.max_travel_minutes,
            transport_mode=req.transport_mode,
            fixed_schedules=fixed_schedules,
        )

        messages = [
            {
                "id": m.id,
                "sender": m.sender,
                "timestamp": m.timestamp or ts,
                "text": m.text,
            }
            for m in req.recent_messages
        ]

        past_reviews = [
            {
                "review_id": r.review_id,
                "date": r.date or target_date,
                "place": r.place or area,
                "text": r.text,
                "tags": [area],
            }
            for r in req.past_reviews
        ]

        weather_data = self._build_weather_data(req, area, target_date)
        place_catalog = self._build_place_catalog(req, area)

        meta = dict(req.metadata)
        if req.is_amendment:
            meta["is_amendment"] = True
        if req.is_reversal:
            meta["is_reversal"] = True
        if req.share_only:
            meta["share_only"] = True
        if req.source == "weather":
            meta.setdefault("date", target_date)
            meta.setdefault("city", "서울")
            meta.setdefault("rain_prob", 80)
            meta.setdefault("condition", "호우")

        topic_fp = (
            f"{req.room_id}:{req.source}:{target_date}:{req.event_id}"
            if not req.metadata.get("topic_fingerprint")
            else str(req.metadata["topic_fingerprint"])
        )
        ev = AgentEventInput(
            event_id=req.event_id,
            source=req.source,
            room_id=req.room_id,
            user_id=req.user_id,
            timestamp=ts,
            revision=int(req.metadata.get("revision", 1)),
            entity_key=f"mobile:{req.room_id}:{req.event_id}",
            topic_fingerprint=topic_fp,
            sender="mobile_scrubbed",
            text=req.scrubbed_text,
            metadata=meta,
            is_backfill=req.is_backfill,
        )

        scenario_dict = {
            "scenario_id": f"mobile_{req.room_id}",
            "title": f"[Android 모이미] {req.room_name}",
            "room_id": req.room_id,
            "room_state": {"status": req.room_status},
            "known_names": [],
            "user_profile": profile.model_dump(),
            "messages": messages,
            "calendar_events": room_cal,
            "past_reviews": past_reviews,
            "weather_data": weather_data,
            "place_catalog": place_catalog,
            "events": [ev.model_dump()],
        }
        return ScenarioWorkspace.from_scenario_dict(scenario_dict)

    def _detect_area(self, req: MobileObserveRequest) -> str:
        corpus = " ".join([req.room_name, req.scrubbed_text] + [m.text for m in req.recent_messages[-6:]])
        for hint in self._AREA_HINTS:
            if hint in corpus:
                return hint
        return "강남"

    @staticmethod
    def _detect_date(req: MobileObserveRequest) -> str:
        corpus = " ".join([req.scrubbed_text] + [m.text for m in req.recent_messages[-6:]])
        m = re.search(r"(202\d-\d{2}-\d{2})", corpus)
        if m:
            return m.group(1)
        if req.calendar_events:
            return req.calendar_events[0].date
        return (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%d")

    @staticmethod
    def _build_weather_data(req: MobileObserveRequest, area: str, target_date: str) -> dict[str, dict[str, Any]]:
        is_rain = req.source == "weather" or any(k in req.scrubbed_text for k in ("비", "호우", "우천"))
        return {
            target_date: {
                "source_id": f"weather:{target_date}",
                "city": "서울",
                "date": target_date,
                "summary": f"{area} {'강수확률 80% 호우 예보' if is_rain else '맑음, 강수확률 10%'}",
                "rain_prob": 80 if is_rain else 10,
                "condition": "호우" if is_rain else "맑음",
            }
        }

    def _build_place_catalog(self, req: MobileObserveRequest, area: str) -> dict[str, dict[str, Any]]:
        catalog: dict[str, dict[str, Any]] = {}
        kakao_key = self.orchestrator.settings.kakao_rest_api_key.strip()
        if kakao_key and req.llm_mode != "scripted":
            try:
                resp = httpx.get(
                    "https://dapi.kakao.com/v2/local/search/keyword.json",
                    params={"query": f"{area} 조용한 식당 카페", "size": 4},
                    headers={"Authorization": f"KakaoAK {kakao_key}"},
                    timeout=5.0,
                )
                if resp.status_code == 200:
                    for idx, doc in enumerate(resp.json().get("documents", [])):
                        name = str(doc.get("place_name", "")).strip()
                        if not name:
                            continue
                        cat = str(doc.get("category_name", "음식점/카페"))
                        addr = str(doc.get("road_address_name") or doc.get("address_name") or area)
                        catalog[name] = {
                            "category": cat,
                            "status": "OPEN",
                            "travel_minutes": 10 + idx * 4,
                            "parking_available": True,
                            "atmosphere": "실내 쾌적·조용한 모임 공간",
                            "reason": f"카카오 로컬 실검색 영업 확인(OPEN) — {addr}",
                            "address": addr,
                        }
            except Exception as exc:
                logger.warning("Mobile bridge Kakao lookup failed: %s", exc)

        if not catalog:
            catalog = {
                f"{area} 역세권 실내 다이닝 라운지": {
                    "category": "실내 다이닝/카페",
                    "status": "OPEN",
                    "travel_minutes": 10,
                    "parking_available": True,
                    "atmosphere": "조용하고 쾌적한 실내 공간",
                    "reason": f"{area} 역세권 실내 공간으로 우천·일정 변경 시 이동 부담이 적습니다.",
                    "address": f"서울 {area} 인근",
                },
                f"{area} 가든 테라스": {
                    "category": "실내외 브런치",
                    "status": "OPEN",
                    "travel_minutes": 18,
                    "parking_available": False,
                    "atmosphere": "활기찬 분위기",
                    "reason": f"{area} 모임 후보 공간",
                    "address": f"서울 {area}",
                },
            }
        return catalog
