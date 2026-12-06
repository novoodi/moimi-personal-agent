package com.navoodi.morimi.service

import com.navoodi.morimi.data.local.UserStatusEntity
import com.navoodi.morimi.data.model.CalendarEvent
import com.navoodi.morimi.data.model.Message
import com.navoodi.morimi.data.model.VerificationStatus
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class DeepAgentBridgeServiceTest {

    @Test
    fun buildObservePayloadJson_scrubsPiiBeforeLeavingDevice() {
        val msgs = listOf(
            Message(id = "m1", roomId = "r1", senderId = "u1", senderName = "김정현", content = "김정현이 010-1234-5678로 연락 달래")
        )
        val json = DeepAgentBridgeService.buildObservePayloadJson(
            roomId = "r1",
            roomName = "여의도 모임방",
            eventId = "ev_1",
            source = "chat",
            rawText = "김정현이 17:30 신촌 시험 겹쳐서 변경해야 해",
            knownNames = listOf("김정현"),
            userStatus = UserStatusEntity(roomId = "r1", preferences = listOf("좋아요: 조용한 곳")),
            recentMessages = msgs,
            calendarEvents = listOf(
                CalendarEvent(id = "c1", title = "시험", date = "2026-12-12", time = "17:00", location = "신촌")
            ),
        )

        val scrubbed = json.getString("scrubbed_text")
        assertFalse("실명이 네트워크 페이로드에 포함되면 안 됨", scrubbed.contains("김정현"))
        assertTrue(scrubbed.contains("[이름]"))
        assertTrue(json.getInt("pii_redactions") >= 1)

        val recent = json.getJSONArray("recent_messages").getJSONObject(0)
        assertFalse(recent.getString("text").contains("010-1234-5678"))
        assertTrue(recent.getString("text").contains("[연락처]"))
    }

    @Test
    fun parseRunResultJson_parsesSilentAndPendingApproval() {
        val silentJson = """
            {
              "run_id": "run_1",
              "final_status": "SILENT",
              "llm_mode_used": "gemini",
              "llm_call_count": 0,
              "external_state_mutated": false,
              "gates": [
                {"gate_number": 2, "gate_name": "사전 차단", "status": "SILENT", "reason": "SILENT_PREFILTER", "llm_called": false}
              ],
              "prepared_package": null,
              "updated_preferences": []
            }
        """.trimIndent()
        val silentRes = DeepAgentBridgeService.parseRunResultJson(silentJson, "r1")
        assertEquals("SILENT", silentRes.finalStatus)
        assertEquals(0, silentRes.llmCallCount)
        assertNull(silentRes.proposal)

        val proposalJson = """
            {
              "run_id": "run_2",
              "final_status": "PENDING_APPROVAL",
              "llm_mode_used": "gemini",
              "llm_call_count": 3,
              "external_state_mutated": false,
              "gates": [
                {"gate_number": 4, "gate_name": "Deep Agents", "status": "PASS", "reason": "조회 완료", "llm_called": true}
              ],
              "prepared_package": {
                "should_speak": true,
                "urgency": "IMMEDIATE",
                "headline": "호우 대비 실내 전환 제안",
                "schedule_diff": {
                  "event_id": "cal_1",
                  "before_summary": "한강",
                  "after_summary": "더현대",
                  "new_date": "2026-12-08",
                  "new_start": "18:30",
                  "new_end": "20:30",
                  "new_location": "여의도 더현대 실내 다이닝"
                },
                "recommended_places": [
                  {"name": "여의도 더현대 실내 다이닝", "address": "서울 영등포구", "reason": "실내 쾌적", "status": "OPEN"},
                  {"name": "파크원 라운지", "address": "서울 영등포구", "reason": "미확인", "status": "UNKNOWN"}
                ],
                "notice_draft": "비 와서 더현대로 옮겨요!",
                "citations": [{"source_id": "ev_w1", "source_type": "weather", "quote": "강수확률 80%"}]
              },
              "updated_preferences": ["좋아요: 실내"]
            }
        """.trimIndent()
        val propRes = DeepAgentBridgeService.parseRunResultJson(proposalJson, "r1")
        assertEquals("PENDING_APPROVAL", propRes.finalStatus)
        assertNotNull(propRes.proposal)
        assertEquals(2, propRes.proposal!!.places.size)
        assertEquals(VerificationStatus.VERIFIED, propRes.proposal!!.places[0].verification)
        assertEquals(VerificationStatus.UNVERIFIED, propRes.proposal!!.places[1].verification)
        assertEquals("여의도 더현대 실내 다이닝", propRes.proposal!!.summary.location)
    }
}
