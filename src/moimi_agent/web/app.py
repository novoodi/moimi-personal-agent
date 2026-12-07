"""FastAPI local console API for Moimi Proactive Personal Agent."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from moimi_agent.agent.orchestrator import MoimiProactiveOrchestrator
from moimi_agent.config import PROJECT_ROOT, load_settings
from moimi_agent.gates.schemas import ScenarioRunResult, UserProfile
from moimi_agent.web.mobile_bridge import MobileBridgeService, MobileObserveRequest

SCENARIOS_DIR = PROJECT_ROOT / "data" / "scenarios"
STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(title="Moimi Proactive Personal Agent Console", version="0.1.0")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

_orchestrator = MoimiProactiveOrchestrator(load_settings())
_mobile_bridge = MobileBridgeService(_orchestrator)


class RunRequest(BaseModel):
    scenario_id: str
    llm_mode: str | None = None
    profile_variant: Literal["default", "profile_b", "custom"] = "default"
    custom_preferences: list[str] | None = None
    custom_max_travel_minutes: int | None = None
    custom_transport_mode: Literal["transit", "car", "walk"] | None = None
    custom_event_text: str | None = None


class HitlDecisionRequest(BaseModel):
    run_id: str
    decision: Literal["approve", "edit", "reject"]
    note: str = ""
    edited_start: str | None = None
    edited_notice: str | None = None


def _read_scenario(scenario_id: str) -> dict[str, Any]:
    path = SCENARIOS_DIR / f"{scenario_id}.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Scenario '{scenario_id}' not found")
    return json.loads(path.read_text(encoding="utf-8"))


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/scenarios")
def list_scenarios() -> list[dict[str, Any]]:
    out = []
    for p in sorted(SCENARIOS_DIR.glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        out.append({
            "scenario_id": d["scenario_id"],
            "title": d["title"],
            "room_id": d["room_id"],
            "room_status": d.get("room_state", {}).get("status", "OPEN"),
            "room_state": d.get("room_state", {}),
            "user_profile": d["user_profile"],
            "has_profile_b": "profile_b" in d,
            "profile_b": d.get("profile_b"),
            "event_count": len(d.get("events", [])),
            "messages": d.get("messages", []),
            "events": d.get("events", []),
            "calendar_events": d.get("calendar_events", []),
        })
    return out


@app.post("/api/run", response_model=ScenarioRunResult)
def run_scenario(req: RunRequest) -> ScenarioRunResult:
    sc = _read_scenario(req.scenario_id)
    if req.custom_event_text and sc.get("events"):
        sc["events"][-1]["text"] = req.custom_event_text

    profile_override: UserProfile | None = None
    if req.profile_variant == "profile_b" and "profile_b" in sc:
        profile_override = UserProfile(**sc["profile_b"])
    else:
        base_prof = UserProfile(**sc["user_profile"])
        if req.custom_preferences is not None or req.custom_max_travel_minutes or req.custom_transport_mode:
            profile_override = base_prof.model_copy(
                update={
                    "preferences": req.custom_preferences if req.custom_preferences is not None else base_prof.preferences,
                    "max_travel_minutes": req.custom_max_travel_minutes or base_prof.max_travel_minutes,
                    "transport_mode": req.custom_transport_mode or base_prof.transport_mode,
                }
            )

    return _orchestrator.run_scenario(
        sc,
        llm_mode_override=req.llm_mode,
        profile_override=profile_override,
    )


@app.post("/api/hitl", response_model=ScenarioRunResult)
def submit_hitl(req: HitlDecisionRequest) -> ScenarioRunResult:
    try:
        return _orchestrator.resume_hitl(
            run_id=req.run_id,
            decision=req.decision,
            note=req.note,
            edited_start=req.edited_start,
            edited_notice=req.edited_notice,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


class AbTestRequest(BaseModel):
    llm_mode: str | None = None


@app.post("/api/ab-test")
def run_ab_test(req: AbTestRequest | None = Body(default=None)) -> dict[str, Any]:
    sc = _read_scenario("s06_personalization_ab_diff")
    mode = req.llm_mode if req else None
    res_a = _orchestrator.run_scenario(sc, llm_mode_override=mode)
    res_b = _orchestrator.run_scenario(sc, llm_mode_override=mode, profile_override=UserProfile(**sc["profile_b"]))
    return {"profile_a": res_a.model_dump(), "profile_b": res_b.model_dump()}


@app.post("/api/mobile/observe", response_model=ScenarioRunResult)
def mobile_observe(req: MobileObserveRequest) -> ScenarioRunResult:
    return _mobile_bridge.observe(req)


@app.post("/api/mobile/hitl", response_model=ScenarioRunResult)
def mobile_hitl(req: HitlDecisionRequest) -> ScenarioRunResult:
    return submit_hitl(req)


@app.post("/api/mobile/reset/{room_id}")
def mobile_reset(room_id: str) -> dict[str, str]:
    _mobile_bridge.reset_room(room_id)
    return {"status": "reset", "room_id": room_id}
