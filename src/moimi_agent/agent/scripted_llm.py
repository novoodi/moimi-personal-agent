"""Scripted BaseChatModel for deterministic offline Deep Agents & HITL execution.

Passed directly into `deepagents.create_deep_agent(model=...)` when LLM_MODE=scripted
(or auto without a live AIza Gemini key) so the real LangGraph state machine,
real @tool calls, Gate 5 retry loops, and HumanInTheLoopMiddleware interrupts
all execute end-to-end without network dependencies.
"""

from __future__ import annotations

import json
import re
import uuid
from typing import Any, Callable, Sequence

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.tools import BaseTool
from pydantic import ConfigDict, Field

from moimi_agent.agent.workspace import ScenarioWorkspace
from moimi_agent.gates.schemas import Citation, PlaceCandidate, PreparedPackage, ScheduleDiff
from moimi_agent.harness.reflection import ReflectionService


class ScriptedDeepAgentChatModel(BaseChatModel):
    """Genuine BaseChatModel driving create_deep_agent deterministically from workspace state."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    workspace: ScenarioWorkspace = Field(exclude=True)
    bound_tool_names: list[str] = Field(default_factory=list)
    call_counter: int = 0

    @property
    def _llm_type(self) -> str:
        return "moimi-scripted-deep-agent"

    def bind_tools(
        self,
        tools: Sequence[dict[str, Any] | type | Callable[..., Any] | BaseTool],
        *,
        tool_choice: str | None = None,
        **kwargs: Any,
    ) -> "ScriptedDeepAgentChatModel":
        names: list[str] = []
        for t in tools:
            if isinstance(t, BaseTool):
                names.append(t.name)
            elif isinstance(t, dict) and "name" in t:
                names.append(str(t["name"]))
            elif hasattr(t, "__name__"):
                names.append(t.__name__)
        return self.model_copy(update={"bound_tool_names": names})

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.call_counter += 1
        tool_msgs = [m for m in messages if isinstance(m, ToolMessage)]
        tool_names_called = {getattr(m, "name", "") for m in tool_msgs}
        retry_msgs = [
            str(m.content) for m in tool_msgs if "[SERVER_VERIFICATION_RETRY" in str(m.content)
        ]
        final_reject_msgs = [
            str(m.content) for m in tool_msgs if "[USER_REJECTED_FINAL]" in str(m.content)
        ]
        committed_msgs = [
            m for m in tool_msgs
            if getattr(m, "name", "") in ("commit_calendar_change", "finalize_group_notice")
            and ('"committed": true' in str(m.content) or '"sent": true' in str(m.content))
        ]

        # Step C: Final HITL resolution completed (approved/edited/final rejected)
        if final_reject_msgs or committed_msgs:
            msg = AIMessage(
                content="사용자 결정(승인/수정/거절)을 반영하여 처리를 완료했습니다."
            )
            return ChatResult(generations=[ChatGeneration(message=msg)])

        # Step A: First turn -> call all relevant read-only tools
        required_reads = {
            "read_chat_thread",
            "read_calendar_events",
            "read_user_profile",
            "search_past_reviews",
            "check_weather_forecast",
            "search_and_verify_places",
        }
        if not required_reads.issubset(tool_names_called):
            cal = self.workspace.calendar_events[0] if self.workspace.calendar_events else {}
            target_date = cal.get("date", "2026-12-08")
            calls = [
                {
                    "id": f"call_read_chat_{uuid.uuid4().hex[:6]}",
                    "name": "read_chat_thread",
                    "args": {"room_id": self.workspace.room_id, "hours": 72},
                },
                {
                    "id": f"call_read_cal_{uuid.uuid4().hex[:6]}",
                    "name": "read_calendar_events",
                    "args": {"date_from": target_date, "date_to": target_date},
                },
                {
                    "id": f"call_read_prof_{uuid.uuid4().hex[:6]}",
                    "name": "read_user_profile",
                    "args": {"user_id": self.workspace.user_profile.user_id},
                },
                {
                    "id": f"call_rag_{uuid.uuid4().hex[:6]}",
                    "name": "search_past_reviews",
                    "args": {"query": self._rag_query(), "top_k": 3},
                },
                {
                    "id": f"call_weather_{uuid.uuid4().hex[:6]}",
                    "name": "check_weather_forecast",
                    "args": {"city": "서울", "date": target_date},
                },
                {
                    "id": f"call_places_{uuid.uuid4().hex[:6]}",
                    "name": "search_and_verify_places",
                    "args": {"query": self._place_query(), "city": "서울"},
                },
            ]
            msg = AIMessage(content="", tool_calls=calls)
            return ChatResult(generations=[ChatGeneration(message=msg)])

        # Step B: Synthesize PreparedPackage from read tool results & retry feedback
        package = self._synthesize_package(retry_msgs=retry_msgs)
        pkg_json = package.model_dump_json(ensure_ascii=False, indent=2)
        content = f"<prepared_package>\n{pkg_json}\n</prepared_package>"

        if not package.should_speak or not package.proposed_actions:
            return ChatResult(generations=[ChatGeneration(message=AIMessage(content=content))])

        action_calls = []
        for idx, act in enumerate(package.proposed_actions):
            action_calls.append({
                "id": f"call_act_{idx}_{uuid.uuid4().hex[:6]}",
                "name": act["tool_name"],
                "args": act["args"],
            })
        msg = AIMessage(content=content, tool_calls=action_calls)
        return ChatResult(generations=[ChatGeneration(message=msg)])

    def _rag_query(self) -> str:
        cal = self.workspace.calendar_events[0] if self.workspace.calendar_events else {}
        loc = cal.get("location", "")
        prefs = " ".join(self.workspace.user_profile.preferences)
        return f"{loc} {self.workspace.user_profile.transport_mode} {prefs}".strip() or "모임 장소"

    def _place_query(self) -> str:
        cal = self.workspace.calendar_events[0] if self.workspace.calendar_events else {}
        return cal.get("location", "서울 모임")

    def _synthesize_package(self, retry_msgs: list[str]) -> PreparedPackage:
        ws = self.workspace
        prof = ws.user_profile
        cal = ws.calendar_events[0] if ws.calendar_events else {
            "event_id": "evt_default",
            "title": "모임",
            "date": "2026-12-08",
            "start_time": "18:00",
            "end_time": "20:00",
            "location": "미정",
        }
        event_id = cal.get("event_id", "evt_default")
        orig_date = cal.get("date", "2026-12-08")
        orig_start = cal.get("start_time", "18:00")
        orig_end = cal.get("end_time", "20:00")
        orig_loc = cal.get("location", "서울")

        # 1) Determine time adjustment against fixed schedules (including 30m travel buffer)
        new_start, new_end, conflict_note = self._resolve_schedule_time(
            orig_date, orig_start, orig_end, orig_loc
        )

        # 2) Build candidates from place_catalog
        all_candidates: list[PlaceCandidate] = []
        for name, info in ws.place_catalog.items():
            all_candidates.append(
                PlaceCandidate(
                    name=name,
                    category=info.get("category", ""),
                    status=info.get("status", "UNKNOWN"),
                    travel_minutes=int(info.get("travel_minutes", 15)),
                    parking_available=bool(info.get("parking_available", False)),
                    atmosphere=info.get("atmosphere", ""),
                    reason=info.get("reason", ""),
                    address=info.get("address", ""),
                )
            )

        # Intentional first-attempt CLOSED trap on s01 to demonstrate real Gate 5 Guardrail self-correction
        is_first_attempt = len(retry_msgs) == 0
        closed_traps = [c for c in all_candidates if c.status == "CLOSED" and "폐업" in c.name]
        if ws.scenario_id == "s01_rain_outdoor_urgent" and is_first_attempt and closed_traps:
            selected = [closed_traps[0]]
        else:
            selected = self._select_best_places(all_candidates, retry_msgs=retry_msgs)

        top_place = selected[0] if selected else PlaceCandidate(name=orig_loc, status="UNKNOWN")
        new_loc = top_place.name

        # 3) Build grounded citations from workspace.valid_sources
        citations: list[Citation] = []
        if ws.latest_event_id and ws.latest_event_id in ws.valid_sources:
            citations.append(
                Citation(
                    source_id=ws.latest_event_id,
                    source_type=ws.events[-1].source if ws.events else "chat",
                    quote=ws.valid_sources[ws.latest_event_id][:80],
                )
            )
        if event_id in ws.valid_sources:
            citations.append(
                Citation(
                    source_id=event_id,
                    source_type="calendar",
                    quote=ws.valid_sources[event_id][:80],
                )
            )
        for p in selected[:2]:
            pkey = f"place:{p.name}"
            if pkey in ws.valid_sources:
                citations.append(
                    Citation(
                        source_id=pkey,
                        source_type="place",
                        quote=f"{p.name} status={p.status}",
                    )
                )
        for rev in ws.past_reviews[:1]:
            rid = rev.get("review_id", "")
            if rid and rid in ws.valid_sources:
                citations.append(
                    Citation(
                        source_id=rid,
                        source_type="review",
                        quote=rev.get("text", "")[:60],
                    )
                )

        # 4) Compose urgency, headline, highlights, and notice draft
        weather_info = ws.weather_data.get(orig_date, {})
        rain_prob = weather_info.get("rain_prob")
        highlights = []
        if new_start != orig_start:
            highlights.append(f"시간 조정: {orig_start}~{orig_end} → {new_start}~{new_end} ({conflict_note})")
        if new_loc != orig_loc:
            status_badge = " [상태: 확인 불가(UNKNOWN)]" if top_place.status == "UNKNOWN" else " [영업 확인(OPEN)]"
            highlights.append(f"장소 변경: {orig_loc} → {new_loc}{status_badge}")
        if rain_prob is not None and rain_prob >= 60:
            highlights.append(f"기상 변수: {orig_date} 강수확률 {rain_prob}% 반영 (실내 전환)")
        if not highlights:
            highlights.append(f"추천 대안 확정: {new_loc}")

        headline = f"[선제 대응] {cal.get('title', '모임')} 변경안 준비 완료 — {new_loc}"
        diff = ScheduleDiff(
            event_id=event_id,
            before_summary=f"{orig_date} {orig_start}~{orig_end} @ {orig_loc}",
            after_summary=f"{orig_date} {new_start}~{new_end} @ {new_loc}",
            new_date=orig_date,
            new_start=new_start,
            new_end=new_end,
            new_location=new_loc,
            change_highlights=highlights,
            conflict_resolved=conflict_note or "날씨/장소 상태/선호 제약 반영",
        )

        unknown_note = (
            "\n※ 일부 후보 장소는 외부 확인 불가(UNKNOWN) 상태이므로 방문 전 영업 확인이 필요합니다."
            if any(p.status == "UNKNOWN" for p in selected)
            else ""
        )
        alt_lines = "\n".join(
            f"- {p.name} ({p.category}, {p.status}, 이동 {p.travel_minutes}분): {p.reason}"
            for p in selected
        )
        notice_draft = (
            f"안녕하세요! {orig_date} {cal.get('title', '모임')} 관련 변경 제안드립니다.\n"
            f"• 일정: {new_start}~{new_end} ({conflict_note or '기상/장소 조건 반영'})\n"
            f"• 추천 장소:\n{alt_lines}{unknown_note}\n"
            f"확인 후 괜찮으시면 이대로 확정할게요!"
        )

        proposed_actions = [
            {
                "tool_name": "commit_calendar_change",
                "args": {
                    "event_id": event_id,
                    "new_date": orig_date,
                    "new_start": new_start,
                    "new_end": new_end,
                    "new_location": new_loc,
                    "summary": f"{cal.get('title', '모임')} ({new_loc})",
                },
            },
            {
                "tool_name": "finalize_group_notice",
                "args": {
                    "room_id": ws.room_id,
                    "notice_text": notice_draft,
                },
            },
        ]

        return PreparedPackage(
            should_speak=True,
            urgency="IMMEDIATE",
            headline=headline,
            schedule_diff=diff,
            recommended_places=selected,
            notice_draft=notice_draft,
            citations=citations,
            proposed_actions=proposed_actions,
        )

    def _resolve_schedule_time(
        self, date: str, start: str, end: str, location: str
    ) -> tuple[str, str, str]:
        s_min = ReflectionService._to_minutes(start) or 1080
        e_min = ReflectionService._to_minutes(end) or 1200
        dur = max(60, e_min - s_min)

        for fs in self.workspace.user_profile.fixed_schedules:
            if fs.date != date:
                continue
            fs_s = ReflectionService._to_minutes(fs.start_time)
            fs_e = ReflectionService._to_minutes(fs.end_time)
            if fs_s is None or fs_e is None:
                continue
            buf = 30
            if s_min < (fs_e + buf) and (e_min + buf) > fs_s:
                shifted_s = fs_e + buf
                # Round up to nearest 30 mins for clean human schedule
                rem = shifted_s % 30
                if rem:
                    shifted_s += (30 - rem)
                shifted_e = shifted_s + dur
                return (
                    f"{shifted_s // 60:02d}:{shifted_s % 60:02d}",
                    f"{shifted_e // 60:02d}:{shifted_e % 60:02d}",
                    f"고정일정 '{fs.title}'({fs.end_time} 종료) + 이동 30분 버퍼 충돌 해소",
                )
        return start, end, ""

    def _select_best_places(
        self, candidates: list[PlaceCandidate], retry_msgs: list[str]
    ) -> list[PlaceCandidate]:
        prof = self.workspace.user_profile
        dislikes = ReflectionService._extract_dislikes(prof.preferences)
        wants_parking = prof.transport_mode == "car" or any(
            "주차" in p and not p.startswith(("싫어요", "불호", "비선호"))
            for p in prof.preferences
        )

        # Also extract any retry-rejected place names
        retry_text = "\n".join(retry_msgs)

        scored: list[tuple[int, PlaceCandidate]] = []
        for c in candidates:
            if c.status == "CLOSED":
                continue
            if c.name in retry_text and "영업하지 않거나" in retry_text:
                continue
            if c.travel_minutes > prof.max_travel_minutes:
                continue
            if wants_parking and not c.parking_available:
                continue

            seg = f"{c.name} {c.category} {c.atmosphere} {c.reason}"
            violated = False
            for d in dislikes:
                toks = ReflectionService._content_tokens(d)
                if toks and all(t in seg for t in toks):
                    violated = True
                    break
            if violated:
                continue

            score = 0
            if c.status == "OPEN":
                score += 100
            if wants_parking and c.parking_available:
                score += 40
            for pref in prof.preferences:
                if pref.startswith(("좋아요", "선호")):
                    val = pref.split(":", 1)[-1].strip()
                    for tok in ReflectionService._content_tokens(val):
                        if tok in seg:
                            score += 20
            # Prefer shorter travel when ankle/walk constrained
            score += max(0, 30 - c.travel_minutes)
            scored.append((score, c))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [c for _, c in scored[:2]]
