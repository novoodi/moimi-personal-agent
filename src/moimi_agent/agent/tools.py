"""Read-only tools (6) and HITL approval-gated action tools (2) for Deep Agents."""

from __future__ import annotations

import json
import logging
from typing import Any

import httpx
from langchain_core.tools import tool

from moimi_agent.agent.workspace import ScenarioWorkspace
from moimi_agent.config import Settings
from moimi_agent.gates.pii_scrubber import PiiScrubber
from moimi_agent.gates.schemas import ToolCallRecord
from moimi_agent.harness.guardrail import GuardrailService
from moimi_agent.harness.review_rag import ReviewRetriever
from moimi_agent.harness.weather_client import OpenMeteoWeatherClient

logger = logging.getLogger(__name__)


def build_tools(workspace: ScenarioWorkspace, settings: Settings) -> tuple[list[Any], list[Any]]:
    """Return (read_only_tools, approval_gated_action_tools) bound to workspace."""

    @tool
    def read_chat_thread(room_id: str, hours: int = 72) -> str:
        """모임 채팅방의 최근 대화 원문(PII 마스킹 + 데이터 격리 적용)을 읽기 전용으로 조회합니다."""
        lines = []
        for msg in workspace.messages:
            mid = msg.get("id", "msg")
            scrubbed = PiiScrubber.scrub(msg.get("text", ""), workspace.known_names)
            workspace.valid_sources[mid] = f"[{msg.get('timestamp', '')}] {scrubbed.text}"
            lines.append(f"- ({mid} @ {msg.get('timestamp', '')}): {scrubbed.text}")
        body = PiiScrubber.wrap_untrusted("\n".join(lines), source_id=room_id)
        workspace.tool_calls.append(
            ToolCallRecord(
                tool_name="read_chat_thread",
                args={"room_id": room_id, "hours": hours},
                result_summary=f"{len(lines)}건 조회 (PII 마스킹 완료)",
                read_only=True,
            )
        )
        return body

    @tool
    def read_calendar_events(date_from: str = "", date_to: str = "") -> str:
        """현재 모임 일정 및 사용자의 고정 일정을 읽기 전용으로 조회합니다."""
        items = []
        for ev in workspace.calendar_events:
            eid = ev.get("event_id", "cal")
            summary = f"{ev.get('date')} {ev.get('start_time')}~{ev.get('end_time')} | {ev.get('title')} @ {ev.get('location')} (status={ev.get('status', 'TENTATIVE')})"
            workspace.valid_sources[eid] = summary
            items.append({"event_id": eid, **ev})
        fixed = [fs.model_dump() for fs in workspace.user_profile.fixed_schedules]
        payload = {"meeting_calendar": items, "user_fixed_schedules": fixed}
        workspace.tool_calls.append(
            ToolCallRecord(
                tool_name="read_calendar_events",
                args={"date_from": date_from, "date_to": date_to},
                result_summary=f"모임일정 {len(items)}건, 고정일정 {len(fixed)}건",
                read_only=True,
            )
        )
        return json.dumps(payload, ensure_ascii=False)

    @tool
    def read_user_profile(user_id: str = "") -> str:
        """사용자의 목표, 선호/불호(preferences), 이동수단 및 최대 이동시간 제약을 조회합니다."""
        p = workspace.user_profile
        workspace.valid_sources[p.user_id] = (
            f"목표:{p.goal} 이동수단:{p.transport_mode} "
            f"최대이동:{p.max_travel_minutes}분 선호:{','.join(p.preferences)}"
        )
        workspace.tool_calls.append(
            ToolCallRecord(
                tool_name="read_user_profile",
                args={"user_id": user_id or p.user_id},
                result_summary=f"선호 {len(p.preferences)}건, 이동수단={p.transport_mode}, 한계={p.max_travel_minutes}분",
                read_only=True,
            )
        )
        return p.model_dump_json()

    @tool
    def search_past_reviews(query: str, top_k: int = 3) -> str:
        """과거 모임 후기 저장소에서 현재 조건과 유사한 후기를 시맨틱-하이브리드로 검색합니다."""
        hits = ReviewRetriever.search(query=query, reviews=workspace.past_reviews, top_k=top_k)
        for h in hits:
            workspace.valid_sources[h["review_id"]] = f"[{h['date']}] {h['place']}: {h['text']}"
        workspace.tool_calls.append(
            ToolCallRecord(
                tool_name="search_past_reviews",
                args={"query": query, "top_k": top_k},
                result_summary=f"관련 후기 {len(hits)}건 검색",
                read_only=True,
            )
        )
        return json.dumps(hits, ensure_ascii=False)

    @tool
    def check_weather_forecast(city: str, date: str) -> str:
        """특정 도시와 날짜의 기상 예보를 조회합니다 (fixture 우선, live 모드 시 Open-Meteo 실기상 조회, 불가 시 UNKNOWN 반환)."""
        record = workspace.weather_data.get(date)
        if record is None and settings.data_source_mode == "live":
            record = OpenMeteoWeatherClient.fetch_daily(city=city, date=date)
        if record is None:
            record = {
                "source_id": f"weather:{date}",
                "city": city,
                "date": date,
                "summary": "확인 불가(예보 범위 초과 또는 실시간 기상 조회 불가)",
                "rain_prob": None,
                "condition": "UNKNOWN",
            }
        src_id = record.get("source_id", f"weather:{date}")
        workspace.valid_sources[src_id] = (
            f"{record.get('date', date)} {record.get('city', city)} "
            f"{record.get('condition', '')} (강수확률 {record.get('rain_prob')}%) - {record.get('summary', '')}"
        )
        workspace.tool_calls.append(
            ToolCallRecord(
                tool_name="check_weather_forecast",
                args={"city": city, "date": date},
                result_summary=f"{date} {record.get('condition', '')} (강수확률={record.get('rain_prob')}%)",
                read_only=True,
            )
        )
        return json.dumps(record, ensure_ascii=False)

    @tool
    def search_and_verify_places(query: str, city: str = "서울") -> str:
        """후보 장소를 검색하고 영업 여부 3-상태(OPEN/CLOSED/UNKNOWN), 이동시간, 주차 가능 여부를 확인합니다."""
        results = []
        for name, info in workspace.place_catalog.items():
            status = GuardrailService.check_place_status(
                name,
                place_catalog=workspace.place_catalog,
                mode=settings.data_source_mode,
                kakao_api_key=settings.kakao_rest_api_key,
            )
            entry = {"name": name, **info, "status": status}
            workspace.valid_sources[f"place:{name}"] = (
                f"{name} | status={status} | {info.get('category', '')} | "
                f"이동={info.get('travel_minutes', 15)}분 | 주차={info.get('parking_available', False)} | "
                f"분위기={info.get('atmosphere', '')}"
            )
            results.append(entry)
        workspace.tool_calls.append(
            ToolCallRecord(
                tool_name="search_and_verify_places",
                args={"query": query, "city": city},
                result_summary=f"장소 후보 {len(results)}건 검증 완료",
                read_only=True,
            )
        )
        return json.dumps(results, ensure_ascii=False)

    @tool
    def commit_calendar_change(
        event_id: str,
        new_date: str,
        new_start: str,
        new_end: str,
        new_location: str,
        summary: str,
    ) -> str:
        """[승인 필수] 확정된 모임 캘린더 일정(날짜/시간/장소)을 실제로 수정 반영합니다."""
        updated = False
        for ev in workspace.calendar_events:
            if ev.get("event_id") == event_id:
                ev["date"] = new_date
                ev["start_time"] = new_start
                ev["end_time"] = new_end
                ev["location"] = new_location
                ev["status"] = "UPDATED_BY_AGENT"
                ev["summary"] = summary
                updated = True
                break
        if not updated:
            workspace.calendar_events.append({
                "event_id": event_id,
                "title": summary,
                "date": new_date,
                "start_time": new_start,
                "end_time": new_end,
                "location": new_location,
                "status": "UPDATED_BY_AGENT",
            })
        workspace.external_state_mutated = True
        workspace.tool_calls.append(
            ToolCallRecord(
                tool_name="commit_calendar_change",
                args={
                    "event_id": event_id,
                    "new_date": new_date,
                    "new_start": new_start,
                    "new_end": new_end,
                    "new_location": new_location,
                    "summary": summary,
                },
                result_summary=f"캘린더 변경 반영 완료 ({new_date} {new_start}~{new_end} @ {new_location})",
                read_only=False,
            )
        )
        return json.dumps({"committed": True, "event_id": event_id, "new_location": new_location}, ensure_ascii=False)

    @tool
    def finalize_group_notice(room_id: str, notice_text: str) -> str:
        """[승인 필수] 모임방에 안내할 최종 공지 초안을 발송 확정합니다."""
        workspace.sent_notices.append({"room_id": room_id, "notice_text": notice_text})
        workspace.external_state_mutated = True
        workspace.tool_calls.append(
            ToolCallRecord(
                tool_name="finalize_group_notice",
                args={"room_id": room_id, "notice_text": notice_text},
                result_summary=f"공지 발송 확정 ({len(notice_text)}자)",
                read_only=False,
            )
        )
        return json.dumps({"sent": True, "room_id": room_id}, ensure_ascii=False)

    read_tools = [
        read_chat_thread,
        read_calendar_events,
        read_user_profile,
        search_past_reviews,
        check_weather_forecast,
        search_and_verify_places,
    ]
    action_tools = [commit_calendar_change, finalize_group_notice]
    return read_tools, action_tools
