"""Unit tests for Gate 5 harness (Guardrail, Reflection, EvidenceChecker) and ReviewRAG."""

from __future__ import annotations

import json

from moimi_agent.agent.tools import build_tools
from moimi_agent.agent.workspace import ScenarioWorkspace
from moimi_agent.config import Settings
from moimi_agent.gates.schemas import Citation, FixedSchedule, PlaceCandidate, PreparedPackage, ScheduleDiff, UserProfile
from moimi_agent.harness.evidence_checker import EvidenceChecker
from moimi_agent.harness.guardrail import GuardrailService
from moimi_agent.harness.reflection import ReflectionService
from moimi_agent.harness.review_rag import ReviewRetriever
from moimi_agent.harness.weather_client import OpenMeteoWeatherClient


def test_guardrail_three_state_no_fail_open() -> None:
    catalog = {
        "영업중 식당": {"status": "OPEN"},
        "폐업 포차": {"status": "CLOSED"},
    }
    res_closed = GuardrailService.verify(
        [PlaceCandidate(name="폐업 포차"), PlaceCandidate(name="영업중 식당")],
        place_catalog=catalog,
        mode="fixture",
    )
    assert res_closed.passed is False
    assert "폐업 포차" in res_closed.feedback_for_retry

    # Missing place in catalog + live without API key -> UNKNOWN (never fail-open OPEN), passes with UNKNOWN preserved
    res_unknown = GuardrailService.verify(
        [PlaceCandidate(name="미확인 라운지", status="OPEN")],
        place_catalog=catalog,
        mode="live",
        kakao_api_key="",
    )
    assert res_unknown.passed is True
    assert res_unknown.updated_candidates[0].status == "UNKNOWN"


def test_reflection_dislikes_travel_parking_and_schedule_conflict() -> None:
    profile = UserProfile(
        user_id="u1",
        name="김정현",
        goal="조용한 모임",
        preferences=["싫어요: 시끄러운 술집", "좋아요: 주차 편리"],
        max_travel_minutes=20,
        transport_mode="car",
        fixed_schedules=[
            FixedSchedule(
                event_id="f1",
                title="시험",
                date="2026-12-12",
                start_time="15:00",
                end_time="17:30",
                location="신촌",
            )
        ],
    )

    bad_place = PlaceCandidate(
        name="시끄러운 술집 하루",
        category="술집",
        status="OPEN",
        travel_minutes=25,
        parking_available=False,
        atmosphere="시끄러운 술집",
        reason="활기참",
    )
    diff_conflict = ScheduleDiff(
        event_id="c1",
        before_summary="18:00",
        after_summary="17:45",
        new_date="2026-12-12",
        new_start="17:45",  # violates 17:30 + 30m buffer = 18:00
        new_end="19:45",
        new_location="강남",
    )
    res_fail = ReflectionService.reflect([bad_place], [], profile, schedule_diff=diff_conflict)
    assert res_fail.passed is False
    assert len(res_fail.violations) == 4

    good_place = PlaceCandidate(
        name="조용한 한식 온기",
        category="한식",
        status="OPEN",
        travel_minutes=12,
        parking_available=True,
        atmosphere="조용함",
        reason="시끄러운 술집은 피하고 조용히 대화 가능",  # prose only; tokens don't match '술집' unless both appear? Wait: '시끄러운' + '술집' in reason! Let's verify clean reason
    )
    clean_place = good_place.model_copy(update={"reason": "조용히 대화 가능한 주차 편리 식당"})
    diff_ok = diff_conflict.model_copy(update={"new_start": "18:30", "new_end": "20:30"})
    res_ok = ReflectionService.reflect([clean_place], [], profile, schedule_diff=diff_ok)
    assert res_ok.passed is True


def test_evidence_checker_strips_hallucinations_and_silences_ungrounded() -> None:
    valid_sources = {"ev_1": "2026-12-08 강수확률 80% 호우 예보"}
    pkg_fake = PreparedPackage(
        should_speak=True,
        headline="가짜 알림",
        citations=[Citation(source_id="fake_msg_99", source_type="chat", quote="없는 말")],
    )
    res_ungrounded = EvidenceChecker.verify(pkg_fake, valid_sources)
    assert res_ungrounded.passed is False
    assert res_ungrounded.ungrounded_silence is True

    pkg_mixed = PreparedPackage(
        should_speak=True,
        headline="실제 알림",
        citations=[
            Citation(source_id="fake_msg_99", source_type="chat", quote="없는 말"),
            Citation(source_id="ev_1", source_type="weather", quote="강수확률 80% 호우 예보"),
        ],
    )
    res_ok = EvidenceChecker.verify(pkg_mixed, valid_sources)
    assert res_ok.passed is True
    assert len(res_ok.valid_citations) == 1
    assert len(res_ok.dropped_citations) == 1


def test_review_retriever_ranks_relevant_review_first() -> None:
    reviews = [
        {"review_id": "r1", "date": "2026-08-01", "place": "강남 카페", "text": "커피 맛있고 조용함", "tags": ["강남"]},
        {"review_id": "r2", "date": "2026-10-18", "place": "익선동", "text": "익선동 골목 주차 최악이라 지하주차 필수", "tags": ["익선동", "주차"]},
    ]
    hits = ReviewRetriever.search("익선동 자차 주차", reviews, top_k=2)
    assert hits
    assert hits[0]["review_id"] == "r2"


def test_check_weather_forecast_no_fake_live_stub(monkeypatch) -> None:
    monkeypatch.setattr(OpenMeteoWeatherClient, "fetch_daily", classmethod(lambda cls, city, date: None))
    ws = ScenarioWorkspace.from_scenario_dict(
        {
            "scenario_id": "test_weather",
            "title": "weather",
            "room_id": "r1",
            "user_profile": {"user_id": "u1", "name": "김정현", "goal": "test"},
            "weather_data": {},
            "events": [],
        }
    )
    live_settings = Settings(data_source_mode="live", weather_api_key="dummy-key")
    read_tools, _ = build_tools(ws, live_settings)
    weather_tool = next(t for t in read_tools if t.name == "check_weather_forecast")
    payload = json.loads(weather_tool.invoke({"city": "서울", "date": "2026-12-20"}))
    assert payload["condition"] == "UNKNOWN"
    assert payload["rain_prob"] is None


def test_open_meteo_client_parses_daily_forecast_and_handles_errors(monkeypatch) -> None:
    class _FakeResp:
        def __init__(self, status_code: int, payload: dict) -> None:
            self.status_code = status_code
            self._payload = payload

        def json(self) -> dict:
            return self._payload

    monkeypatch.setattr(
        "moimi_agent.harness.weather_client.httpx.get",
        lambda *args, **kwargs: _FakeResp(
            200,
            {
                "daily": {
                    "weather_code": [65],
                    "precipitation_probability_max": [85],
                    "temperature_2m_max": [7.2],
                    "temperature_2m_min": [1.5],
                }
            },
        ),
    )
    ok = OpenMeteoWeatherClient.fetch_daily("여의도 한강공원", "2026-12-08")
    assert ok is not None
    assert ok["condition"] == "호우"
    assert ok["rain_prob"] == 85
    assert "서울 여의도" in ok["summary"]

    monkeypatch.setattr(
        "moimi_agent.harness.weather_client.httpx.get",
        lambda *args, **kwargs: _FakeResp(500, {}),
    )
    assert OpenMeteoWeatherClient.fetch_daily("서울", "2026-12-08") is None
