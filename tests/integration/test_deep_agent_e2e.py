"""E2E Integration tests running real create_deep_agent + HumanInTheLoopMiddleware + FastAPI."""

from __future__ import annotations

import copy
from dataclasses import replace

from fastapi.testclient import TestClient

from moimi_agent.agent.orchestrator import MoimiProactiveOrchestrator
from moimi_agent.cli import load_scenario, main as cli_main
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
    assert res.llm_call_count == 0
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


def test_digest_route_returns_digest_ready_without_mutation() -> None:
    orch = MoimiProactiveOrchestrator(load_settings())
    sc = copy.deepcopy(load_scenario("s04_already_resolved_silent"))
    sc["room_state"] = {"status": "OPEN"}
    sc["events"][0]["text"] = "다음 주 모임 참고용 맛집 후보 공유드려요"
    sc["events"][0]["metadata"] = {"digest_only": True}

    res = orch.run_scenario(sc, llm_mode_override="scripted")
    assert res.final_status == "DIGEST_READY"
    assert res.external_state_mutated is False
    assert res.prepared_package is not None
    assert res.prepared_package.urgency == "DIGEST"
    assert res.prepared_package.citations


def test_max_llm_calls_budget_cap_blocks_safely() -> None:
    capped_settings = replace(load_settings(), max_llm_calls_per_event=1)
    orch = MoimiProactiveOrchestrator(capped_settings)
    sc = load_scenario("s01_rain_outdoor_urgent")

    res = orch.run_scenario(sc, llm_mode_override="scripted")
    assert res.final_status == "SILENT"
    assert res.external_state_mutated is False
    assert any("SILENT_BUDGET_CAP" in g.reason for g in res.gates)


def test_cli_llm_choices_accepts_all_providers(monkeypatch) -> None:
    import sys

    called: list[str] = []

    def _fake_ab(sc_id: str) -> dict:
        called.append(sc_id)
        return load_scenario(sc_id)

    monkeypatch.setattr("moimi_agent.cli.load_scenario", _fake_ab)
    # Run ab-test with scripted via patched run_scenario to verify parser accepts anthropic/openai too
    monkeypatch.setattr(
        MoimiProactiveOrchestrator,
        "run_scenario",
        lambda self, sc, llm_mode_override=None, profile_override=None: type(
            "R", (), {"prepared_package": None}
        )(),
    )
    for provider in ("anthropic", "openai", "gemini", "scripted", "auto"):
        monkeypatch.setattr(sys, "argv", ["moimi-agent", "ab-test", "--llm", provider])
        assert cli_main(["ab-test", "--llm", provider]) == 0


def test_web_chat_send_stateful_silence_duplicate_and_proactive_hitl() -> None:
    client = TestClient(app)

    # 1) Scenarios expose friendly chat room metadata
    resp_list = client.get("/api/scenarios")
    assert resp_list.status_code == 200
    first_room = resp_list.json()[0]
    assert first_room["room_name"] == "여의도 한강 피크닉 방"
    assert first_room["short_tag"] == "s01"
    assert first_room["trigger_label"]
    assert first_room["participants"]

    # Reset room before testing stateful chat flow
    r_reset = client.post("/api/chat/reset/s01_rain_outdoor_urgent")
    assert r_reset.status_code == 200

    # 2) Chatter stays SILENT with 0 LLM calls
    r_chat_silent = client.post(
        "/api/chat/send",
        json={
            "scenario_id": "s01_rain_outdoor_urgent",
            "text": "ㅋㅋㅋㅋ 완전 좋아",
            "llm_mode": "scripted",
        },
    )
    assert r_chat_silent.status_code == 200
    assert r_chat_silent.json()["final_status"] == "SILENT"
    assert r_chat_silent.json()["llm_call_count"] == 0

    # 3) Actionable message escalates -> PENDING_APPROVAL, then duplicate message stays SILENT_UNCHANGED
    r_chat_action = client.post(
        "/api/chat/send",
        json={
            "scenario_id": "s01_rain_outdoor_urgent",
            "text": "비 와서 실내로 옮겨야 할 듯",
            "llm_mode": "scripted",
        },
    )
    assert r_chat_action.status_code == 200
    action_data = r_chat_action.json()
    assert action_data["final_status"] == "PENDING_APPROVAL"
    assert action_data["external_state_mutated"] is False

    r_chat_dup = client.post(
        "/api/chat/send",
        json={
            "scenario_id": "s01_rain_outdoor_urgent",
            "text": "비 와서 실내로 옮겨야 할 듯",
            "llm_mode": "scripted",
        },
    )
    assert r_chat_dup.status_code == 200
    assert r_chat_dup.json()["final_status"] == "SILENT"
    assert any("SILENT_UNCHANGED" in g["reason"] for g in r_chat_dup.json()["gates"])

    # 4) Approve HITL action -> APPROVED & external_state_mutated=True
    r_hitl = client.post(
        "/api/hitl",
        json={"run_id": action_data["run_id"], "decision": "approve"},
    )
    assert r_hitl.status_code == 200
    assert r_hitl.json()["final_status"] == "APPROVED"
    assert r_hitl.json()["external_state_mutated"] is True

    # Clean up room ledger
    assert client.post("/api/chat/reset/s01_rain_outdoor_urgent").status_code == 200


def test_persistent_rooms_crud_fixed_schedule_and_websocket() -> None:
    import uuid

    client = TestClient(app)
    unique_email = f"owner_{uuid.uuid4().hex[:6]}@moimi.kr"
    r_reg = client.post(
        "/api/auth/register",
        json={"email": unique_email, "password": "pass1234", "display_name": "김정현"},
    )
    assert r_reg.status_code == 200

    # 1) Create private custom room (authenticated)
    r_create = client.post(
        "/api/rooms",
        json={
            "room_name": "성수 브런치 테스트방",
            "participants": ["김정현", "박서준"],
            "meeting_title": "성수 주말 브런치",
            "meeting_date": "2026-12-12",
            "start_time": "18:00",
            "end_time": "20:00",
            "location": "성수역",
        },
    )
    assert r_create.status_code == 200
    created = r_create.json()
    room_key = created["room_key"]
    assert room_key.startswith("custom_")
    assert created["is_preset"] is False

    try:
        # 2) Persist profile + fixed schedule
        r_prof = client.put(
            f"/api/rooms/{room_key}/profile",
            json={
                "preferences": ["좋아요: 역세권 실내", "싫어요: 웨이팅"],
                "max_travel_minutes": 25,
                "transport_mode": "transit",
            },
        )
        assert r_prof.status_code == 200
        assert r_prof.json()["max_travel_minutes"] == 25

        r_fs = client.post(
            f"/api/rooms/{room_key}/fixed-schedules",
            json={
                "title": "신촌 시험",
                "date": "2026-12-12",
                "start_time": "15:00",
                "end_time": "17:30",
                "location": "신촌",
            },
        )
        assert r_fs.status_code == 200
        fs_list = r_fs.json()["fixed_schedules"]
        assert len(fs_list) == 1
        fs_id = fs_list[0]["event_id"]

        # 3) Connect WebSocket and verify presence + live room_updated broadcast on chat send
        with client.websocket_connect(f"/ws/rooms/{room_key}") as ws:
            presence_msg = ws.receive_json()
            assert presence_msg["type"] == "presence"
            assert presence_msg["online_count"] >= 1
            assert "김정현" in presence_msg["online_users"]

            r_chat = client.post(
                "/api/chat/send",
                json={
                    "scenario_id": room_key,
                    "sender": "김정현",
                    "text": "비 와서 실내로 옮기고 시험 끝나고 18:30으로 조정하자",
                    "llm_mode": "scripted",
                },
            )
            assert r_chat.status_code == 200
            assert r_chat.json()["final_status"] == "PENDING_APPROVAL"

            broadcast_msg = ws.receive_json()
            assert broadcast_msg["type"] == "room_updated"
            assert broadcast_msg["room_key"] == room_key
            assert len(broadcast_msg["room"]["messages"]) == 2
            assert broadcast_msg["room"]["latest_run"]["final_status"] == "PENDING_APPROVAL"

        # 4) Verify persisted state via GET /api/rooms & delete fixed schedule
        r_rooms = client.get("/api/rooms")
        assert r_rooms.status_code == 200
        room_match = next(r for r in r_rooms.json() if r["room_key"] == room_key)
        assert len(room_match["messages"]) == 2
        assert room_match["user_profile"]["max_travel_minutes"] == 25

        r_del_fs = client.delete(f"/api/rooms/{room_key}/fixed-schedules/{fs_id}")
        assert r_del_fs.status_code == 200
        assert r_del_fs.json()["fixed_schedules"] == []
    finally:
        r_del = client.delete(f"/api/rooms/{room_key}")
        assert r_del.status_code == 200


def test_health_and_live_weather_check_endpoint(monkeypatch) -> None:
    from moimi_agent.harness.weather_client import OpenMeteoWeatherClient

    client = TestClient(app)
    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"

    monkeypatch.setattr(
        OpenMeteoWeatherClient,
        "fetch_daily",
        classmethod(
            lambda cls, city, date: {
                "source_id": f"weather:openmeteo:{date}",
                "provider": "open-meteo",
                "city": "서울 여의도",
                "date": date,
                "condition": "호우",
                "rain_prob": 85,
                "temp_min": 2.0,
                "temp_max": 6.0,
                "summary": f"서울 여의도 {date} 호우 (강수확률 85%, 2~6°C)",
            }
        ),
    )

    r_live = client.post(
        "/api/rooms/s01_rain_outdoor_urgent/live-check",
        json={"llm_mode": "scripted"},
    )
    assert r_live.status_code == 200
    body = r_live.json()
    assert body["weather"]["condition"] == "호우"
    assert body["run_result"]["final_status"] == "PENDING_APPROVAL"
    assert client.post("/api/chat/reset/s01_rain_outdoor_urgent").status_code == 200


def test_private_room_isolation_and_invite_join() -> None:
    import uuid
    import pytest
    from starlette.websockets import WebSocketDisconnect

    guest_client = TestClient(app)
    user_a = TestClient(app)
    user_b = TestClient(app)

    # 1) Guest cannot create private rooms
    assert (
        guest_client.post(
            "/api/rooms",
            json={
                "room_name": "무단 방",
                "meeting_date": "2026-12-15",
            },
        ).status_code
        == 401
    )

    # Register User A & User B
    suffix = uuid.uuid4().hex[:6]
    assert (
        user_a.post(
            "/api/auth/register",
            json={"email": f"a_{suffix}@moimi.kr", "password": "pw1234", "display_name": "방장A"},
        ).status_code
        == 200
    )
    assert (
        user_b.post(
            "/api/auth/register",
            json={"email": f"b_{suffix}@moimi.kr", "password": "pw1234", "display_name": "친구B"},
        ).status_code
        == 200
    )

    # 2) User A creates a private room
    r_create = user_a.post(
        "/api/rooms",
        json={
            "room_name": "비밀 연말 모임방",
            "participants": ["방장A", "친구B"],
            "meeting_title": "비밀 송년회",
            "meeting_date": "2026-12-15",
            "start_time": "19:00",
            "end_time": "21:00",
            "location": "성수역",
        },
    )
    assert r_create.status_code == 200
    created = r_create.json()
    room_key = created["room_key"]
    invite_token = created["invite_token"]
    assert created["is_private"] is True
    assert invite_token

    try:
        # 3) Neither Guest nor uninvited User B can see or access User A's private room
        assert all(r["room_key"] != room_key for r in guest_client.get("/api/rooms").json())
        assert all(r["room_key"] != room_key for r in user_b.get("/api/rooms").json())
        assert (
            user_b.post(
                "/api/chat/send",
                json={"scenario_id": room_key, "text": "몰래 들어가기", "llm_mode": "scripted"},
            ).status_code
            == 403
        )
        assert user_b.delete(f"/api/rooms/{room_key}").status_code == 403
        with pytest.raises(WebSocketDisconnect) as ws_exc:
            with user_b.websocket_connect(f"/ws/rooms/{room_key}"):
                pass
        assert ws_exc.value.code == 4403

        # 4) User B joins via invite token -> now visible & accessible, but still cannot delete
        r_join = user_b.post("/api/rooms/join", json={"invite_token": invite_token})
        assert r_join.status_code == 200
        assert any(r["room_key"] == room_key for r in user_b.get("/api/rooms").json())
        assert (
            user_b.post(
                "/api/chat/send",
                json={"scenario_id": room_key, "sender": "친구B", "text": "ㅋㅋㅋㅋ 반가워", "llm_mode": "scripted"},
            ).status_code
            == 200
        )
        assert user_b.delete(f"/api/rooms/{room_key}").status_code == 403
    finally:
        assert user_a.delete(f"/api/rooms/{room_key}").status_code == 200


def test_kakao_oauth_login_and_callback_flow(monkeypatch) -> None:
    from urllib.parse import parse_qs, urlparse
    import uuid
    import moimi_agent.web.app as web_app

    monkeypatch.setattr(
        web_app,
        "_settings",
        replace(
            web_app._settings,
            kakao_oauth_client_id="test_kakao_rest_key",
            kakao_oauth_client_secret="",
        ),
    )

    class _FakeResp:
        def __init__(self, status_code: int, payload: dict) -> None:
            self.status_code = status_code
            self._payload = payload

        def json(self) -> dict:
            return self._payload

    kakao_uid = int(uuid.uuid4().hex[:8], 16)

    def _fake_post(url: str, data: dict | None = None, **kwargs):
        assert url == "https://kauth.kakao.com/oauth/token"
        assert data is not None
        assert data["client_id"] == "test_kakao_rest_key"
        assert "client_secret" not in data
        return _FakeResp(200, {"access_token": "fake_kakao_access_token"})

    def _fake_get(url: str, headers: dict | None = None, **kwargs):
        assert url == "https://kapi.kakao.com/v2/user/me"
        assert headers is not None
        assert headers["Authorization"] == "Bearer fake_kakao_access_token"
        return _FakeResp(
            200,
            {
                "id": kakao_uid,
                "kakao_account": {"profile": {"nickname": "카카오테스터"}},
            },
        )

    monkeypatch.setattr(web_app.httpx, "post", _fake_post)
    monkeypatch.setattr(web_app.httpx, "get", _fake_get)

    client = TestClient(app)
    me_before = client.get("/api/auth/me")
    assert me_before.status_code == 200
    assert me_before.json()["oauth"]["kakao_enabled"] is True

    login_resp = client.get("/api/auth/kakao/login?join=testinvite", follow_redirects=False)
    assert login_resp.status_code == 307
    loc = login_resp.headers["location"]
    assert loc.startswith("https://kauth.kakao.com/oauth/authorize?")
    qs = parse_qs(urlparse(loc).query)
    assert qs["client_id"] == ["test_kakao_rest_key"]
    assert qs["redirect_uri"][0].endswith("/api/auth/kakao/callback")
    state = qs["state"][0]

    cb_resp = client.get(
        f"/api/auth/kakao/callback?code=fake_code&state={state}",
        follow_redirects=False,
    )
    assert cb_resp.status_code == 307
    assert cb_resp.headers["location"] == "/?join=testinvite"
    assert "moimi_session" in cb_resp.cookies

    me_after = client.get("/api/auth/me")
    assert me_after.status_code == 200
    me_json = me_after.json()
    assert me_json["authenticated"] is True
    assert me_json["user"]["display_name"] == "카카오테스터"
    assert me_json["user"]["auth_provider"] == "kakao"
    assert me_json["user"]["email"] == f"kakao_{kakao_uid}@kakao.local"


def test_account_display_name_update_and_clean_room_notices() -> None:
    import uuid

    owner_client = TestClient(app)
    friend_client = TestClient(app)
    suffix = uuid.uuid4().hex[:6]

    assert (
        owner_client.post(
            "/api/auth/register",
            json={"email": f"nick_a_{suffix}@moimi.kr", "password": "pw1234", "display_name": "카카오_3307"},
        ).status_code
        == 200
    )
    assert (
        friend_client.post(
            "/api/auth/register",
            json={"email": f"nick_b_{suffix}@moimi.kr", "password": "pw1234", "display_name": "민지"},
        ).status_code
        == 200
    )

    # 1) PUT /api/auth/me updates display_name cleanly
    r_upd = owner_client.put("/api/auth/me", json={"display_name": "정현"})
    assert r_upd.status_code == 200
    assert r_upd.json()["user"]["display_name"] == "정현"
    assert owner_client.get("/api/auth/me").json()["user"]["display_name"] == "정현"

    # 2) Creating room posts clean Moimi welcome notice & preserves owner as participant
    r_room = owner_client.post(
        "/api/rooms",
        json={
            "room_name": "주말 한강 톡",
            "participants": [],
            "meeting_title": "한강 피크닉",
            "meeting_date": "2026-12-12",
            "start_time": "14:00",
            "end_time": "17:00",
            "location": "여의나루역",
        },
    )
    assert r_room.status_code == 200
    room = r_room.json()
    room_key = room["room_key"]
    try:
        assert room["participants"] == ["정현"]
        assert len(room["messages"]) == 1
        assert room["messages"][0]["sender"] == "모이미"
        assert room["messages"][0]["is_notice"] is True
        assert "비공개 모임방이 열렸습니다" in room["messages"][0]["text"]

        # 3) Joining via invite appends join notice
        r_join = friend_client.post("/api/rooms/join", json={"invite_token": room["invite_token"]})
        assert r_join.status_code == 200
        joined = r_join.json()
        assert joined["participants"] == ["정현", "민지"]
        assert joined["messages"][-1]["sender"] == "모이미"
        assert joined["messages"][-1]["is_notice"] is True
        assert "민지님이 모임방에 참여했습니다." in joined["messages"][-1]["text"]
    finally:
        assert owner_client.delete(f"/api/rooms/{room_key}").status_code == 200
