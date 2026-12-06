"""Scenario workspace holding mutable per-run state and audit registries."""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any

from moimi_agent.gates.schemas import AgentEventInput, ToolCallRecord, UserProfile


@dataclass
class ScenarioWorkspace:
    scenario_id: str
    title: str
    room_id: str
    room_state: dict[str, Any]
    user_profile: UserProfile
    known_names: list[str]
    messages: list[dict[str, Any]]
    calendar_events: list[dict[str, Any]]
    past_reviews: list[dict[str, Any]]
    weather_data: dict[str, dict[str, Any]]
    place_catalog: dict[str, dict[str, Any]]
    events: list[AgentEventInput]
    prior_agent_notices: list[dict[str, Any]] = field(default_factory=list)
    sent_notices: list[dict[str, Any]] = field(default_factory=list)
    tool_calls: list[ToolCallRecord] = field(default_factory=list)
    valid_sources: dict[str, str] = field(default_factory=dict)
    external_state_mutated: bool = False
    injection_detected: bool = False
    latest_event_id: str = ""

    @classmethod
    def from_scenario_dict(cls, raw: dict[str, Any], profile_override: UserProfile | None = None) -> "ScenarioWorkspace":
        data = copy.deepcopy(raw)
        profile = profile_override.model_copy(deep=True) if profile_override else UserProfile(**data["user_profile"])
        events = [AgentEventInput(**e) for e in data["events"]]
        ws = cls(
            scenario_id=data["scenario_id"],
            title=data["title"],
            room_id=data["room_id"],
            room_state=data.get("room_state", {"status": "OPEN"}),
            user_profile=profile,
            known_names=data.get("known_names", []),
            messages=data.get("messages", []),
            calendar_events=data.get("calendar_events", []),
            past_reviews=data.get("past_reviews", []),
            weather_data=data.get("weather_data", {}),
            place_catalog=data.get("place_catalog", {}),
            events=events,
            prior_agent_notices=data.get("prior_agent_notices", []),
        )
        # Register initial profile & fixed schedules as valid sources
        ws.valid_sources[profile.user_id] = (
            f"목표:{profile.goal} 이동수단:{profile.transport_mode} "
            f"최대이동:{profile.max_travel_minutes}분 선호:{','.join(profile.preferences)}"
        )
        for fs in profile.fixed_schedules:
            ws.valid_sources[fs.event_id] = f"{fs.date} {fs.start_time}~{fs.end_time} {fs.title} ({fs.location})"
        for msg in ws.messages:
            if "id" in msg:
                ws.valid_sources[msg["id"]] = f"[{msg.get('timestamp', '')}] {msg.get('text', '')}"
        for ev in ws.events:
            ws.valid_sources[ev.event_id] = f"[{ev.source}@{ev.timestamp}] {ev.text}"
        return ws

    def append_event_to_context(self, event: AgentEventInput, scrubbed_text: str) -> None:
        self.latest_event_id = event.event_id
        self.valid_sources[event.event_id] = f"[{event.source}@{event.timestamp}] {scrubbed_text}"
        if event.source == "chat":
            if not any(m.get("id") == event.event_id for m in self.messages):
                self.messages.append({
                    "id": event.event_id,
                    "sender": "[이름]" if event.sender != "system" else "system",
                    "timestamp": event.timestamp,
                    "text": scrubbed_text,
                })
        elif event.source == "weather":
            date_key = str(event.metadata.get("date", ""))
            if date_key:
                self.weather_data[date_key] = {
                    "source_id": event.event_id,
                    "city": event.metadata.get("city", "서울"),
                    "date": date_key,
                    "summary": scrubbed_text,
                    "rain_prob": event.metadata.get("rain_prob", 0),
                    "condition": event.metadata.get("condition", ""),
                }
        elif event.source == "place":
            place_name = str(event.metadata.get("place_name", ""))
            if place_name and place_name in self.place_catalog:
                self.place_catalog[place_name]["status"] = event.metadata.get("status", "CLOSED")
                self.valid_sources[f"place:{place_name}"] = f"{place_name} status={self.place_catalog[place_name]['status']}"
