"""Integration tests for Android Moimi <-> Deep Agents mobile bridge endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient

from moimi_agent.web.app import app


def test_mobile_bridge_chatter_resolved_action_and_hitl() -> None:
    client = TestClient(app)
    room_id = "test_android_room_01"
    client.post(f"/api/mobile/reset/{room_id}")

    # 1) Initial backfill stored silently (0 LLM calls)
    r_bf = client.post(
        "/api/mobile/observe",
        json={
            "room_id": room_id,
            "room_name": "여의도 모임방",
            "event_id": "msg_bf_1",
            "source": "chat",
            "scrubbed_text": "[이름]이 이번 주 모임 잡자고 함",
            "is_backfill": True,
            "llm_mode": "scripted",
        },
    )
    assert r_bf.status_code == 200
    assert r_bf.json()["final_status"] == "SILENT"
    assert r_bf.json()["llm_call_count"] == 0

    # 2) Chatter stays silent (0 LLM calls)
    r_chat = client.post(
        "/api/mobile/observe",
        json={
            "room_id": room_id,
            "room_name": "여의도 모임방",
            "event_id": "msg_chat_2",
            "source": "chat",
            "scrubbed_text": "ㅋㅋㅋㅋ 완전 좋아 ㅇㅋ",
            "llm_mode": "scripted",
        },
    )
    assert r_chat.status_code == 200
    assert r_chat.json()["final_status"] == "SILENT"
    assert r_chat.json()["llm_call_count"] == 0

    # 3) Confirmed locked room stays silent
    r_locked = client.post(
        "/api/mobile/observe",
        json={
            "room_id": room_id,
            "room_name": "여의도 모임방",
            "room_status": "CONFIRMED_LOCKED",
            "event_id": "msg_locked_3",
            "source": "chat",
            "scrubbed_text": "혹시 장소 어디였지?",
            "llm_mode": "scripted",
        },
    )
    assert r_locked.status_code == 200
    assert r_locked.json()["final_status"] == "SILENT"
    assert any("SILENT_RESOLVED" in g["reason"] for g in r_locked.json()["gates"])

    # 4) Weather alert triggers Deep Agent + HITL Pending Approval
    r_alert = client.post(
        "/api/mobile/observe",
        json={
            "room_id": room_id,
            "room_name": "여의도 모임방",
            "event_id": "ev_weather_4",
            "source": "weather",
            "scrubbed_text": "여의도 강수확률 80% 호우 특보로 야외 피크닉 진행 어려움",
            "pii_redactions": 1,
            "preferences": ["좋아요: 실내 쾌적"],
            "recent_messages": [
                {"id": "msg_bf_1", "sender": "[이름]", "timestamp": "2026-12-06T12:00:00+09:00", "text": "여의도에서 보자"}
            ],
            "calendar_events": [
                {"id": "fixed_1", "title": "학교 수업", "date": "2026-12-08", "start_time": "15:00", "end_time": "17:30", "location": "신촌"}
            ],
            "llm_mode": "scripted",
        },
    )
    assert r_alert.status_code == 200
    body = r_alert.json()
    assert body["final_status"] == "PENDING_APPROVAL"
    assert body["prepared_package"]["should_speak"] is True
    assert len(body["prepared_package"]["recommended_places"]) >= 1
    run_id = body["run_id"]

    # 5) Reject via /api/mobile/hitl learns preference & keeps external_state_mutated=False
    r_rej = client.post(
        "/api/mobile/hitl",
        json={"run_id": run_id, "decision": "reject", "note": "시끄러운 술집은 싫어요"},
    )
    assert r_rej.status_code == 200
    rej_body = r_rej.json()
    assert rej_body["final_status"] == "REJECTED"
    assert rej_body["external_state_mutated"] is False
    assert "싫어요: 시끄러운 술집" in rej_body["updated_preferences"]
