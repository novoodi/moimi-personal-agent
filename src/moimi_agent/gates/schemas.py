"""Pydantic v2 domain schemas for Moimi Proactive Personal Agent."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class AgentEventInput(BaseModel):
    event_id: str
    source: Literal["chat", "calendar", "weather", "place", "tick"]
    room_id: str
    user_id: str
    timestamp: str
    revision: int = 1
    entity_key: str
    topic_fingerprint: str
    sender: str = "system"
    text: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    is_backfill: bool = False


class FixedSchedule(BaseModel):
    event_id: str
    title: str
    date: str
    start_time: str  # HH:MM
    end_time: str    # HH:MM
    location: str


class UserProfile(BaseModel):
    user_id: str
    name: str
    goal: str
    preferences: list[str] = Field(default_factory=list)
    max_travel_minutes: int = 40
    transport_mode: Literal["transit", "car", "walk"] = "transit"
    fixed_schedules: list[FixedSchedule] = Field(default_factory=list)


class PlaceCandidate(BaseModel):
    name: str
    category: str = ""
    status: Literal["OPEN", "CLOSED", "UNKNOWN"] = "UNKNOWN"
    travel_minutes: int = 15
    parking_available: bool = False
    atmosphere: str = ""
    reason: str = ""
    address: str = ""


class ScheduleDiff(BaseModel):
    event_id: str
    before_summary: str
    after_summary: str
    new_date: str
    new_start: str
    new_end: str
    new_location: str
    change_highlights: list[str] = Field(default_factory=list)
    conflict_resolved: str = ""


class Citation(BaseModel):
    source_id: str
    source_type: Literal["chat", "calendar", "weather", "place", "review", "profile"]
    quote: str


class PreparedPackage(BaseModel):
    should_speak: bool = True
    silence_reason: str | None = None
    urgency: Literal["IMMEDIATE", "DIGEST", "NONE"] = "IMMEDIATE"
    headline: str = ""
    schedule_diff: ScheduleDiff | None = None
    recommended_places: list[PlaceCandidate] = Field(default_factory=list)
    notice_draft: str = ""
    citations: list[Citation] = Field(default_factory=list)
    proposed_actions: list[dict[str, Any]] = Field(default_factory=list)


GateStatus = Literal[
    "PASS",
    "SILENT",
    "ESCALATE",
    "RETRY",
    "PENDING_APPROVAL",
    "APPROVED",
    "REJECTED",
    "EDITED",
]


class GateTrace(BaseModel):
    gate_number: int
    gate_name: str
    status: GateStatus
    reason: str
    llm_called: bool = False
    details: dict[str, Any] = Field(default_factory=dict)


class ToolCallRecord(BaseModel):
    tool_name: str
    args: dict[str, Any] = Field(default_factory=dict)
    result_summary: str = ""
    read_only: bool = True


class HitlActionItem(BaseModel):
    tool_name: str
    args: dict[str, Any] = Field(default_factory=dict)
    allowed_decisions: list[str] = Field(default_factory=lambda: ["approve", "edit", "reject"])


class ScenarioRunResult(BaseModel):
    run_id: str
    scenario_id: str
    scenario_title: str
    llm_mode_used: Literal["gemini", "anthropic", "openai", "scripted"]
    router_model: str = ""
    deep_agent_model: str = ""
    llm_call_count: int = 0
    gates: list[GateTrace] = Field(default_factory=list)
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    verification_attempts: int = 0
    final_status: Literal[
        "SILENT",
        "DIGEST_READY",
        "PENDING_APPROVAL",
        "APPROVED",
        "EDITED",
        "REJECTED",
        "FAILED",
    ]
    prepared_package: PreparedPackage | None = None
    pending_hitl_actions: list[HitlActionItem] = Field(default_factory=list)
    external_state_mutated: bool = False
    updated_preferences: list[str] = Field(default_factory=list)
    langsmith_run_url: str | None = None
    error: str | None = None
