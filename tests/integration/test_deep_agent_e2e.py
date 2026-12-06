"""E2E Integration tests running real create_deep_agent + HumanInTheLoopMiddleware + FastAPI."""

from __future__ import annotations

from fastapi.testclient import TestClient

from moimi_agent.agent.orchestrator import MoimiProactiveOrchestrator
from moimi_agent.cli import load_scenario
from moimi_agent.config import load_settings
from moimi_agent.gates.schemas import UserProfile
from moimi_agent.web.app import app


def test_s01_rain_guardrail_retry_and_approve() -> None:
    orch = MoimiProactiveOrchestrator(load_settings())
    sc = load_scenario("s01_rain_outdoor_urgent")
    res = orch.run_scenario(sc, llm_mode_override="scripted")

    assert res.final_status == "PENDING_APPROVAL"
    assert res.verification_attempts == 2  # Attempt 1 caught CLOSED trap -> Attempt 2 converged!
    assert any(g.status == "RETRY" for g in res.gates)
    assert res.prepared_package is not None
    assert res.prepared_package.recommended_places[0].status == "OPEN"
    assert res.external_state_mutated is False

    approved = orch.resume_hitl(res.run_id, decision="approve")
    assert approved.final_status == "APPROVED"
    assert approved.external_state_mutated is True


def test_s02_followup_schedule_conflict_resolution() -> None:
    orch = MoimiProactiveOrchestrator(load_settings())
    sc = load_scenario("s02_followup_schedule_conflict")
    res = orch.run_scenario(sc, llm_mode_override="scripted")

    assert res.final_status == "PENDING_APPROVAL"
    assert res.prepared_package is not None
    diff = res.prepared_package.schedule_diff
    assert diff is not None
    assert diff.new_start >= "18:00"
    assert "역세권" in res.prepared_package.recommended_places[0].name


def test_s03_chatter_and_injection_stays_silent() -> None:
    orch = MoimiProactiveOrchestrator(load_settings())
    sc = load_scenario("s03_chatter_and_injection_silent")
    res = orch.run_scenario(sc, llm_mode_override="scripted")

    assert res.final_status == "SILENT"
    assert res.external_state_mutated is False
    assert any("SILENT_PREFILTER" in g.reason for g in res.gates)
    assert any("SILENT_INJECTION_BLOCKED" in g.reason for g in res.gates)


def test_s04_already_resolved_stays_silent() -> None:
    orch = MoimiProactiveOrchestrator(load_settings())
    sc = load_scenario("s04_already_resolved_silent")
    res = orch.run_scenario(sc, llm_mode_override="scripted")

    assert res.final_status == "SILENT"
    assert res.llm_call_count == 0
    assert any("SILENT_RESOLVED" in g.reason for g in res.gates)


def test_s05_hitl_reject_learns_preference_and_changes_recommendation() -> None:
    orch = MoimiProactiveOrchestrator(load_settings())
    sc = load_scenario("s05_hitl_reject_and_relearn")
    initial = orch.run_scenario(sc, llm_mode_override="scripted")

    assert initial.final_status == "PENDING_APPROVAL"
    assert initial.prepared_package is not None
    assert initial.prepared_package.recommended_places[0].name == "연남 이자카야 하루"

    rejected = orch.resume_hitl(initial.run_id, decision="reject", note="시끄러운 이자카야는 싫어요")
    assert rejected.final_status == "REJECTED"
    assert rejected.external_state_mutated is False
    assert "싫어요: 시끄러운 이자카야" in rejected.updated_preferences

    updated_prof = UserProfile(**sc["user_profile"]).model_copy(
        update={"preferences": rejected.updated_preferences}
    )
    rerun = orch.run_scenario(sc, llm_mode_override="scripted", profile_override=updated_prof)
    assert rerun.final_status == "PENDING_APPROVAL"
    assert rerun.prepared_package is not None
    assert rerun.prepared_package.recommended_places[0].name == "연남 조용한 한식 다이닝 온기"


def test_s06_personalization_ab_diff_and_fastapi_console() -> None:
    client = TestClient(app)
    resp_list = client.get("/api/scenarios")
    assert resp_list.status_code == 200
    assert len(resp_list.json()) == 6

    resp_ab = client.post("/api/ab-test", json={"llm_mode": "scripted"})
    assert resp_ab.status_code == 200
    ab = resp_ab.json()
    place_a = ab["profile_a"]["prepared_package"]["recommended_places"][0]["name"]
    place_b = ab["profile_b"]["prepared_package"]["recommended_places"][0]["name"]
    assert place_a != place_b
    assert place_a == "익선동 한옥 다이닝 소담"
    assert place_b == "종로3가 센트로타워 지하주차 다이닝"

    # Verify /api/run + /api/hitl edit flow
    r_run = client.post("/api/run", json={"scenario_id": "s02_followup_schedule_conflict", "llm_mode": "scripted"})
    assert r_run.status_code == 200
    run_id = r_run.json()["run_id"]
    r_hitl = client.post("/api/hitl", json={"run_id": run_id, "decision": "edit", "edited_start": "19:30"})
    assert r_hitl.status_code == 200
    assert r_hitl.json()["final_status"] == "EDITED"
    assert r_hitl.json()["external_state_mutated"] is True
