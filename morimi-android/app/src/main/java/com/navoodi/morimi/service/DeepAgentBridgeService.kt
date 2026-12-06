package com.navoodi.morimi.service

import android.os.Build
import android.util.Log
import com.navoodi.morimi.BuildConfig
import com.navoodi.morimi.data.local.UserStatusEntity
import com.navoodi.morimi.data.model.CalendarEvent
import com.navoodi.morimi.data.model.MeetingSummary
import com.navoodi.morimi.data.model.Message
import com.navoodi.morimi.data.model.RecommendedPlace
import com.navoodi.morimi.data.model.VerificationStatus
import com.navoodi.morimi.data.repository.FeedbackEntry
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter

data class ProactiveGateTrace(
    val gateNumber: Int,
    val gateName: String,
    val status: String,
    val reason: String,
    val llmCalled: Boolean,
)

data class ProactiveScheduleDiff(
    val eventId: String,
    val beforeSummary: String,
    val afterSummary: String,
    val newDate: String,
    val newStart: String,
    val newEnd: String,
    val newLocation: String,
)

data class ProactiveProposal(
    val runId: String,
    val headline: String,
    val urgency: String,
    val scheduleDiff: ProactiveScheduleDiff?,
    val places: List<RecommendedPlace>,
    val noticeDraft: String,
    val citations: List<String>,
    val summary: MeetingSummary,
)

data class ProactiveRunResponse(
    val runId: String,
    val finalStatus: String,
    val llmModeUsed: String,
    val llmCallCount: Int,
    val externalStateMutated: Boolean,
    val gates: List<ProactiveGateTrace>,
    val proposal: ProactiveProposal?,
    val updatedPreferences: List<String>,
)

/**
 * 온디바이스 모이미 앱(프라이버시 방화벽) <-> Python LangChain Deep Agents 서버 브리지.
 *
 * 핵심 원칙:
 *   채팅 원문·실명·연락처는 기기 밖으로 절대 나가지 않는다.
 *   [buildObservePayloadJson] 내부에서 [PiiScrubber.scrub]을 선행 실행해
 *   마스킹된 텍스트만 백엔드(`/api/mobile/observe`)로 전송한다.
 */
object DeepAgentBridgeService {

    private const val TAG = "DeepAgentBridge"
    private const val DEFAULT_PORT = 8001
    private val ISO_FMT = DateTimeFormatter.ISO_OFFSET_DATE_TIME.withZone(ZoneId.of("Asia/Seoul"))

    fun resolveBaseUrl(): String {
        val configured = BuildConfig.DEEP_AGENT_URL.trim().trimEnd('/')
        if (configured.isNotBlank()) return configured
        val isEmulator = Build.FINGERPRINT.contains("generic", ignoreCase = true) ||
            Build.FINGERPRINT.contains("emulator", ignoreCase = true) ||
            Build.MODEL.contains("sdk_gphone", ignoreCase = true) ||
            Build.MODEL.contains("Android SDK", ignoreCase = true) ||
            Build.HARDWARE.contains("ranchu", ignoreCase = true) ||
            Build.HARDWARE.contains("goldfish", ignoreCase = true)
        return if (isEmulator) "http://10.0.2.2:$DEFAULT_PORT" else "http://127.0.0.1:$DEFAULT_PORT"
    }

    /**
     * 순수 Kotlin JSON 직렬화 (JVM 단위 테스트 가능).
     * 호출자가 원문을 넘기더라도 여기서 [PiiScrubber.scrub]을 강제 적용해 실명·연락처 유출을 차단한다.
     */
    fun buildObservePayloadJson(
        roomId: String,
        roomName: String,
        roomStatus: String = "OPEN",
        userId: String = "mobile_user",
        userName: String = "나",
        eventId: String,
        source: String = "chat",
        rawText: String,
        knownNames: List<String> = emptyList(),
        isBackfill: Boolean = false,
        isAmendment: Boolean = false,
        isReversal: Boolean = false,
        userStatus: UserStatusEntity? = null,
        recentMessages: List<Message> = emptyList(),
        calendarEvents: List<CalendarEvent> = emptyList(),
        pastReviews: List<FeedbackEntry> = emptyList(),
        metadata: Map<String, Any> = emptyMap(),
        timestampMillis: Long = System.currentTimeMillis(),
    ): JSONObject {
        val scrubbedEvent = PiiScrubber.scrub(rawText, knownNames)
        val msgArray = JSONArray()
        recentMessages.takeLast(12).forEach { msg ->
            val sc = PiiScrubber.scrub(msg.content, knownNames + msg.senderName)
            msgArray.put(
                JSONObject().apply {
                    put("id", msg.id)
                    put("sender", "[참여자]")
                    put("timestamp", ISO_FMT.format(Instant.ofEpochMilli(msg.timestamp)))
                    put("text", sc.text)
                }
            )
        }

        val calArray = JSONArray()
        calendarEvents.forEach { cal ->
            val start = cal.time.ifBlank { "18:00" }
            val endHour = (start.substringBefore(":").toIntOrNull() ?: 18).coerceAtMost(21) + 2
            val end = "${endHour.toString().padStart(2, '0')}:${start.substringAfter(":", "00")}"
            calArray.put(
                JSONObject().apply {
                    put("id", cal.id)
                    put("title", cal.title)
                    put("date", cal.date)
                    put("start_time", start)
                    put("end_time", end)
                    put("location", cal.placeName.ifBlank { cal.location })
                    put("category", cal.category.ifBlank { "모임" })
                    if (cal.roomId != null) put("room_id", cal.roomId) else put("room_id", JSONObject.NULL)
                }
            )
        }

        val revArray = JSONArray()
        pastReviews.take(10).forEachIndexed { idx, rev ->
            revArray.put(
                JSONObject().apply {
                    put("review_id", "mob_rev_${idx + 1}")
                    put("date", rev.date)
                    put("place", rev.targetPlaces.firstOrNull() ?: "")
                    put("text", PiiScrubber.scrub(rev.feedback, knownNames).text)
                }
            )
        }

        val metaObj = JSONObject()
        metadata.forEach { (k, v) -> metaObj.put(k, v) }

        return JSONObject().apply {
            put("room_id", roomId)
            put("room_name", roomName)
            put("room_status", roomStatus)
            put("user_id", userId)
            put("user_name", userName)
            put("event_id", eventId)
            put("source", source)
            put("scrubbed_text", scrubbedEvent.text)
            put("pii_redactions", scrubbedEvent.redactions)
            put("timestamp", ISO_FMT.format(Instant.ofEpochMilli(timestampMillis)))
            put("is_backfill", isBackfill)
            put("is_amendment", isAmendment)
            put("is_reversal", isReversal)
            put("preferences", JSONArray(userStatus?.preferences ?: emptyList<String>()))
            put("availability", JSONArray(userStatus?.availability ?: emptyList<String>()))
            put("recent_messages", msgArray)
            put("calendar_events", calArray)
            put("past_reviews", revArray)
            put("metadata", metaObj)
        }
    }

    /** 순수 Kotlin 응답 JSON 파서 (JVM 단위 테스트 가능). */
    fun parseRunResultJson(rawJson: String, roomId: String): ProactiveRunResponse {
        val root = JSONObject(rawJson)
        val runId = root.optString("run_id")
        val finalStatus = root.optString("final_status", "SILENT")
        val llmModeUsed = root.optString("llm_mode_used", "scripted")
        val llmCallCount = root.optInt("llm_call_count", 0)
        val mutated = root.optBoolean("external_state_mutated", false)

        val gates = mutableListOf<ProactiveGateTrace>()
        val gatesArr = root.optJSONArray("gates") ?: JSONArray()
        for (i in 0 until gatesArr.length()) {
            val g = gatesArr.getJSONObject(i)
            gates.add(
                ProactiveGateTrace(
                    gateNumber = g.optInt("gate_number"),
                    gateName = g.optString("gate_name"),
                    status = g.optString("status"),
                    reason = g.optString("reason"),
                    llmCalled = g.optBoolean("llm_called", false),
                )
            )
        }

        val prefs = mutableListOf<String>()
        val prefArr = root.optJSONArray("updated_preferences") ?: JSONArray()
        for (i in 0 until prefArr.length()) {
            prefs.add(prefArr.optString(i))
        }

        val pkg = root.optJSONObject("prepared_package")
        val proposal = if (pkg != null && pkg.optBoolean("should_speak", false)) {
            val diffObj = pkg.optJSONObject("schedule_diff")
            val diff = diffObj?.let {
                ProactiveScheduleDiff(
                    eventId = it.optString("event_id"),
                    beforeSummary = it.optString("before_summary"),
                    afterSummary = it.optString("after_summary"),
                    newDate = it.optString("new_date"),
                    newStart = it.optString("new_start"),
                    newEnd = it.optString("new_end"),
                    newLocation = it.optString("new_location"),
                )
            }
            val places = mutableListOf<RecommendedPlace>()
            val placeArr = pkg.optJSONArray("recommended_places") ?: JSONArray()
            for (i in 0 until placeArr.length()) {
                val p = placeArr.getJSONObject(i)
                val statusStr = p.optString("status", "UNKNOWN").uppercase()
                val verification = when (statusStr) {
                    "OPEN" -> VerificationStatus.VERIFIED
                    "CLOSED" -> VerificationStatus.NOT_FOUND
                    else -> VerificationStatus.UNVERIFIED
                }
                places.add(
                    RecommendedPlace(
                        name = p.optString("name"),
                        address = p.optString("address"),
                        reason = p.optString("reason"),
                        verification = verification,
                    )
                )
            }
            val citations = mutableListOf<String>()
            val citArr = pkg.optJSONArray("citations") ?: JSONArray()
            for (i in 0 until citArr.length()) {
                val c = citArr.getJSONObject(i)
                citations.add("[${c.optString("source_id")}] ${c.optString("quote")}")
            }
            val headline = pkg.optString("headline")
            val noticeDraft = pkg.optString("notice_draft")
            val summary = MeetingSummary(
                roomId = roomId,
                summary = headline,
                location = diff?.newLocation ?: places.firstOrNull()?.name.orEmpty(),
                meetingDate = diff?.newDate.orEmpty(),
                recommendation = noticeDraft,
                places = places,
            )
            ProactiveProposal(
                runId = runId,
                headline = headline,
                urgency = pkg.optString("urgency", "IMMEDIATE"),
                scheduleDiff = diff,
                places = places,
                noticeDraft = noticeDraft,
                citations = citations,
                summary = summary,
            )
        } else null

        return ProactiveRunResponse(
            runId = runId,
            finalStatus = finalStatus,
            llmModeUsed = llmModeUsed,
            llmCallCount = llmCallCount,
            externalStateMutated = mutated,
            gates = gates,
            proposal = proposal,
            updatedPreferences = prefs,
        )
    }

    suspend fun observe(
        roomId: String,
        roomName: String,
        roomStatus: String = "OPEN",
        userId: String = "mobile_user",
        userName: String = "나",
        eventId: String,
        source: String = "chat",
        rawText: String,
        knownNames: List<String> = emptyList(),
        isBackfill: Boolean = false,
        isAmendment: Boolean = false,
        isReversal: Boolean = false,
        userStatus: UserStatusEntity? = null,
        recentMessages: List<Message> = emptyList(),
        calendarEvents: List<CalendarEvent> = emptyList(),
        pastReviews: List<FeedbackEntry> = emptyList(),
        metadata: Map<String, Any> = emptyMap(),
    ): ProactiveRunResponse = withContext(Dispatchers.IO) {
        val payload = buildObservePayloadJson(
            roomId = roomId,
            roomName = roomName,
            roomStatus = roomStatus,
            userId = userId,
            userName = userName,
            eventId = eventId,
            source = source,
            rawText = rawText,
            knownNames = knownNames,
            isBackfill = isBackfill,
            isAmendment = isAmendment,
            isReversal = isReversal,
            userStatus = userStatus,
            recentMessages = recentMessages,
            calendarEvents = calendarEvents,
            pastReviews = pastReviews,
            metadata = metadata,
        )
        val rawResp = postJson("${resolveBaseUrl()}/api/mobile/observe", payload)
        parseRunResultJson(rawResp, roomId)
    }

    suspend fun decideHitl(
        runId: String,
        roomId: String,
        decision: String,
        note: String = "",
        editedStart: String? = null,
        editedNotice: String? = null,
    ): ProactiveRunResponse = withContext(Dispatchers.IO) {
        val payload = JSONObject().apply {
            put("run_id", runId)
            put("decision", decision)
            put("note", note)
            if (!editedStart.isNullOrBlank()) put("edited_start", editedStart)
            if (!editedNotice.isNullOrBlank()) put("edited_notice", editedNotice)
        }
        val rawResp = postJson("${resolveBaseUrl()}/api/mobile/hitl", payload)
        parseRunResultJson(rawResp, roomId)
    }

    private fun postJson(urlStr: String, payload: JSONObject): String {
        val conn = (URL(urlStr).openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            connectTimeout = 8_000
            readTimeout = 45_000
            doOutput = true
            setRequestProperty("Content-Type", "application/json; charset=utf-8")
        }
        try {
            conn.outputStream.use { os ->
                os.write(payload.toString().toByteArray(Charsets.UTF_8))
            }
            val code = conn.responseCode
            val stream = if (code in 200..299) conn.inputStream else conn.errorStream
            val text = stream?.bufferedReader(Charsets.UTF_8)?.readText() ?: ""
            if (code !in 200..299) {
                Log.e(TAG, "HTTP $code from $urlStr: $text")
                throw IllegalStateException("Deep Agent 서버 오류 (HTTP $code)")
            }
            return text
        } finally {
            conn.disconnect()
        }
    }
}
