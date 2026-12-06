package com.navoodi.morimi.ui.screen.chat

import android.app.Application
import android.util.Log
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.viewModelScope
import com.google.firebase.auth.FirebaseAuth
import com.navoodi.morimi.MoimApp
import com.navoodi.morimi.data.local.UserStatusEntity
import com.navoodi.morimi.data.model.CalendarEvent
import com.navoodi.morimi.data.model.MeetingSummary
import com.navoodi.morimi.data.model.Message
import com.navoodi.morimi.data.pipeline.CompressionPlanner
import com.navoodi.morimi.data.pipeline.MemberScope
import com.navoodi.morimi.data.pipeline.StatusCompressionPipeline
import com.navoodi.morimi.data.repository.CalendarRepository
import com.navoodi.morimi.data.repository.ChatRepository
import com.navoodi.morimi.data.repository.MetricsRepository.FeedbackTarget
import com.navoodi.morimi.service.AssistantEvent
import com.navoodi.morimi.service.AssistantEventTracker
import com.navoodi.morimi.service.AssistantOrchestrator
import com.navoodi.morimi.service.DeepAgentBridgeService
import com.navoodi.morimi.service.FcmService
import com.navoodi.morimi.service.OrchestratorResult
import com.navoodi.morimi.service.ProactiveGateTrace
import com.navoodi.morimi.service.ProactiveProposal
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch

sealed class SummaryState {
    data object Idle : SummaryState()
    data object Loading : SummaryState()
    data class Success(val summary: MeetingSummary) : SummaryState()
    data class Error(val message: String) : SummaryState()
}

sealed class LeaveState {
    data object Idle : LeaveState()
    data object Loading : LeaveState()
    data object Done : LeaveState()
    data class Error(val message: String) : LeaveState()
}

data class AssistantDebugEntry(val emoji: String, val label: String, val content: String)

sealed class ProactiveAgentState {
    data object Idle : ProactiveAgentState()
    data class Checking(val label: String) : ProactiveAgentState()
    data class Silent(val reason: String, val llmCalls: Int, val gates: List<ProactiveGateTrace>) : ProactiveAgentState()
    data class ProposalReady(val proposal: ProactiveProposal, val gates: List<ProactiveGateTrace>) : ProactiveAgentState()
    data class ActionCompleted(val message: String, val gates: List<ProactiveGateTrace>) : ProactiveAgentState()
    data class Error(val message: String) : ProactiveAgentState()
}

class ChatViewModel(
    application: Application,
    savedStateHandle: SavedStateHandle
) : AndroidViewModel(application) {

    private val auth = FirebaseAuth.getInstance()
    private val llmService = (application as MoimApp).llmService
    private val userStatusRepository = (application as MoimApp).userStatusRepository
    private val compressionPipeline: StatusCompressionPipeline = (application as MoimApp).compressionPipeline
    private val agentOrchestrator: AssistantOrchestrator = (application as MoimApp).agentOrchestrator
    private val feedbackRepository = (application as MoimApp).feedbackRepository
    private val summaryRepository = (application as MoimApp).summaryRepository
    private val metricsRepository = (application as MoimApp).metricsRepository
    val roomId: String = checkNotNull(savedStateHandle["roomId"])

    companion object {
        private const val TAG = "ChatViewModel"
        // 증분 압축 스케줄(트리거 개수·창 크기·따라잡기 상한)은 CompressionPlanner가 정한다
    }

    // 현재 로그인 uid — UI에서 isMe 판단에 사용
    val currentUid: String? get() = ChatRepository.currentUid

    val room = ChatRepository.getRoomFlow(roomId)
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), null)

    val messages: StateFlow<List<Message>> = ChatRepository.getMessagesFlow(roomId)
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), emptyList())

    private val _inputText = MutableStateFlow("")
    val inputText: StateFlow<String> = _inputText.asStateFlow()

    private val _summaryState = MutableStateFlow<SummaryState>(SummaryState.Idle)
    val summaryState: StateFlow<SummaryState> = _summaryState.asStateFlow()

    private val _leaveState = MutableStateFlow<LeaveState>(LeaveState.Idle)
    val leaveState: StateFlow<LeaveState> = _leaveState.asStateFlow()

    private val _agentProgress = MutableStateFlow("")
    val agentProgress: StateFlow<String> = _agentProgress.asStateFlow()

    private val _debugLog = MutableStateFlow<List<AssistantDebugEntry>>(emptyList())
    val debugLog: StateFlow<List<AssistantDebugEntry>> = _debugLog.asStateFlow()

    private val _proactiveState = MutableStateFlow<ProactiveAgentState>(ProactiveAgentState.Idle)
    val proactiveState: StateFlow<ProactiveAgentState> = _proactiveState.asStateFlow()

    private val _latestProactiveGates = MutableStateFlow<List<ProactiveGateTrace>>(emptyList())
    val latestProactiveGates: StateFlow<List<ProactiveGateTrace>> = _latestProactiveGates.asStateFlow()

    private val seenProactiveMsgIds = HashSet<String>()
    private var proactiveHistoryPrimed = false

    private var compressionJob: Job? = null

    // 멤버 변화(이탈·재입장) 시 프로필 재구성 — 앱 스코프 백그라운드, 화면을 막지 않는다.
    // 끝나기 전에는 오케스트레이터가 오래된 프로필을 쓰지 않는다(MemberScope.profileUsable).
    private var rebuildJob: Job? = null
    private var rebuildAttemptedFor: Set<String>? = null

    // 압축이 끝난 메시지 id — 누가 보냈든, 압축 도중·늦게 도착했든 id가 없으면 다음 회차에 압축된다.
    // 메인 스레드(viewModelScope)에서만 읽고 쓴다.
    private val compressedIds = HashSet<String>()
    private var compressedIdsLoaded = false

    /** 현재 방 멤버 uid. 방 정보를 아직 못 받았으면 null(멤버 필터 없음 — 이전 동작) */
    private val currentMemberIds: Set<String>?
        get() = room.value?.participantUids?.toSet()?.takeIf { it.isNotEmpty() }

    // 백그라운드 성향 압축 진행 여부 — "스피너 없는" 플로팅 상태배지 표시용
    private val _isCompressing = MutableStateFlow(false)
    val isCompressing: StateFlow<Boolean> = _isCompressing.asStateFlow()

    // 후기 팝업 — 추천받은 방 재진입 시, 아직 후기 미작성이면 노출 (RAG 데이터 확보)
    private val _showFeedbackPrompt = MutableStateFlow(false)
    val showFeedbackPrompt: StateFlow<Boolean> = _showFeedbackPrompt.asStateFlow()
    private var pendingFeedbackTarget: FeedbackTarget? = null
    private val _feedbackError = MutableStateFlow<String?>(null)
    val feedbackError: StateFlow<String?> = _feedbackError.asStateFlow()

    // 이 방에 저장된(영속 복원 포함) 지난 추천이 있는지 — "지난 추천 보기" 진입점 노출 근거
    val hasSavedSummary: StateFlow<Boolean> = ChatRepository.summaries
        .map { it.containsKey(roomId) }
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), false)

    init {
        viewModelScope.launch {
            try {
                if (feedbackRepository.shouldPromptFeedback(roomId)) {
                    pendingFeedbackTarget = metricsRepository.feedbackTargetFor(roomId)
                    _showFeedbackPrompt.value = true
                }
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (error: Exception) {
                Log.e(TAG, "후기 대상 조회 실패", error)
                _feedbackError.value = "후기 대상을 확인하지 못했습니다. 방에 다시 들어와 주세요."
            }
        }
        // 메시지가 바뀔 때마다(내 전송·다른 사람 전송·늦은 도착 모두) 압축할 때가 됐는지 본다
        viewModelScope.launch {
            messages.collect { msgs ->
                if (msgs.isEmpty()) return@collect
                if (!compressedIdsLoaded) {
                    val updatedAt = runCatching { userStatusRepository.getStatus(roomId)?.lastUpdated }.getOrNull()
                    compressedIds += CompressionPlanner.initiallyCompressed(msgs, updatedAt)
                    compressedIdsLoaded = true
                }
                maybeCompress()
                observeIncomingMessages(msgs)
            }
        }
        // 멤버 목록(Firestore participantUids)이 바뀌면 프로필이 아직 유효한지 확인하고 필요하면 재구성
        viewModelScope.launch {
            combine(
                room.map { it?.participantUids?.toSet()?.takeIf { ids -> ids.isNotEmpty() } }.distinctUntilChanged(),
                messages,
            ) { members, msgs -> members to msgs }
                .collect { (members, msgs) ->
                    if (members != null && msgs.isNotEmpty()) maybeRebuildProfile(members, msgs)
                }
        }
    }

    /**
     * 나간 사람이 섞였거나(이탈) 빠진 멤버 발언이 있으면(재입장) 현재 멤버 대화로 프로필을 다시 만든다.
     * 같은 멤버 구성에 대해서는 한 번만 시도한다 — 실패하면 프로필 없이 추천하고, 방에 다시 들어올 때 재시도.
     */
    private suspend fun maybeRebuildProfile(members: Set<String>, msgs: List<Message>) {
        if (rebuildJob?.isActive == true || rebuildAttemptedFor == members) return
        val status = runCatching { userStatusRepository.getStatus(roomId) }.getOrNull()
        if (!MemberScope.needsRebuild(status, members, msgs.map { it.senderId }.toSet())) return
        rebuildAttemptedFor = members
        val appScope = getApplication<MoimApp>().applicationScope
        rebuildJob = appScope.launch(Dispatchers.IO) {
            val result = runCatching { compressionPipeline.rebuild(roomId, msgs, members) }
                .onFailure { Log.e(TAG, "프로필 재구성 예외 — 프로필 없이 진행", it) }
                .getOrNull()
            Log.d(TAG, "프로필 재구성 roomId=$roomId 멤버 ${members.size}명 결과=$result")
            if (result == StatusCompressionPipeline.RebuildResult.REBUILT ||
                result == StatusCompressionPipeline.RebuildResult.EMPTY
            ) {
                // 재구성이 다룬 메시지는 다시 증분 압축하지 않는다(메인 스레드에서 표시)
                kotlinx.coroutines.withContext(Dispatchers.Main) { compressedIds += msgs.map { it.id } }
            }
        }
    }

    /**
     * 후기 팝업/입력에서 저장 — 온디바이스 임베딩 인덱싱 후 다음 추천 RAG에 반영.
     * 임베딩은 수십 초 걸리므로 **applicationScope**에서 실행한다 — 저장 직후 사용자가
     * 화면을 벗어나 ViewModel이 파괴돼도 임베딩이 취소되지 않고 끝까지 완료된다.
     */
    fun submitFeedback(text: String, rating: Int = 0) {
        if (text.isBlank() || rating !in 0..5 || !_showFeedbackPrompt.value) return
        val target = pendingFeedbackTarget
        _showFeedbackPrompt.value = false
        // 이 후기의 대상 장소와 작성자 — 불만이면 다음 추천에서 그 장소를 빼고(ComplaintGate),
        // 작성자가 방을 나가면 반영하지 않는다
        val decided = com.navoodi.morimi.data.repository.CalendarRepository.events.value
            .filter { it.roomId == roomId && it.placeName.isNotBlank() }.map { it.placeName }
        val recommended = ChatRepository.summaries.value[roomId]?.places?.map { it.name }.orEmpty()
        val targets = com.navoodi.morimi.service.ComplaintGate.feedbackTargets(decided, recommended)
        val author = currentUid.orEmpty()
        getApplication<MoimApp>().applicationScope.launch {
            try {
                feedbackRepository.append(text, roomId, rating, authorUid = author, targetPlaces = targets)
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (error: Exception) {
                Log.e(TAG, "후기 저장 실패", error)
                _feedbackError.value = "후기 저장을 완료하지 못했습니다. 저장 상태를 확인해 주세요."
                return@launch
            }
            if (rating > 0 && target != null) {
                try {
                    // 임베딩 도중 새 추천이 생겨도 입력창을 열 때의 실행에만 연결한다.
                    val learned = metricsRepository.attachSatisfaction(target, rating)
                    if (learned != null) {
                        Log.d(TAG, "만족도 $rating/5 반영 — 재학습 보정 ${learned.appliedDeltas.size}건")
                    }
                } catch (cancelled: CancellationException) {
                    throw cancelled
                } catch (error: Exception) {
                    Log.e(TAG, "만족도 학습 저장 실패", error)
                    _feedbackError.value = "후기는 저장됐지만 평점을 다음 추천에 반영하지 못했습니다."
                }
            }
        }
    }

    fun dismissFeedbackPrompt() {
        _showFeedbackPrompt.value = false
        pendingFeedbackTarget = null
    }

    fun dismissFeedbackError() { _feedbackError.value = null }

    fun onInputChange(text: String) { _inputText.value = text }

    fun sendMessage() {
        val text = _inputText.value.trim()
        if (text.isBlank()) return
        _inputText.value = ""
        val senderName = auth.currentUser?.displayName ?: "나"
        // 압축은 여기서 트리거하지 않는다 — 전송된 메시지가 messages 흐름에 들어오면 maybeCompress가 본다
        viewModelScope.launch { ChatRepository.sendMessage(roomId, text, senderName) }
    }

    /**
     * 아직 압축되지 않은 메시지가 충분히 쌓였으면 백그라운드로 압축한다(동시에 한 회차만).
     * 이번 회차가 다루는 id만 끝난 뒤 표시하므로, 압축 도중 도착한 메시지는 끝나고 바로 다음 회차에 잡힌다.
     * 실패하면 표시하지 않는다 — 다음 메시지가 올 때 다시 시도(실패 즉시 재시도 루프 없음).
     */
    private fun maybeCompress(force: Boolean = false) {
        if (compressionJob?.isActive == true || !compressedIdsLoaded) return
        val plan = CompressionPlanner.plan(messages.value, compressedIds, force) ?: return
        val members = currentMemberIds
        compressionJob = viewModelScope.launch {
            _isCompressing.value = true
            var ok = true
            try {
                for (batch in plan.batches) {
                    ok = compressionPipeline.compress(roomId, batch, members) && ok
                }
            } finally {
                _isCompressing.value = false
            }
            if (ok) {
                compressedIds += plan.coveredIds
                if (plan.skipped > 0) Log.w(TAG, "압축 따라잡기 상한 — 옛 메시지 ${plan.skipped}건 건너뜀")
                maybeCompress() // 압축 중 도착한 메시지
            } else {
                Log.w(TAG, "압축 실패 — 다음 메시지 도착 시 재시도")
            }
        }
    }

    /**
     * Phase 3: 자율 검증 하네스 기반 요약.
     * Guardrail 검증을 통과한 결과만 [_summaryState]에 emit된다.
     */
    fun summarize() {
        val msgs = messages.value
        if (msgs.isEmpty()) {
            _summaryState.value = SummaryState.Error("채팅 내역이 없습니다")
            return
        }
        _summaryState.value = SummaryState.Loading
        _agentProgress.value = ""
        _debugLog.value = emptyList()
        // 버튼을 누른 시점까지의 메시지는 10개가 안 쌓였어도 프로필에 반영한다(누락 방지)
        maybeCompress(force = true)
        val appScope = getApplication<MoimApp>().applicationScope
        appScope.launch {
            try {
                // 진행 중 압축(압축 중 도착분의 후속 회차 포함)이 끝날 때까지 기다린다
                while (compressionJob?.isActive == true) compressionJob?.join()

                val userStatus = userStatusRepository.getStatus(roomId)
                // 재구성(rebuildJob)은 기다리지 않는다 — 끝나기 전 프로필은 오케스트레이터가 쓰지 않는다
                val memberIds = currentMemberIds
                    ?: runCatching { ChatRepository.getRoomById(roomId) }.getOrNull()
                        ?.participantUids?.toSet()?.takeIf { it.isNotEmpty() }
                Log.d(TAG, "orchestrate 시작 — roomId=$roomId 멤버=${memberIds?.size} userStatus=$userStatus")

                _debugLog.value = _debugLog.value + AssistantDebugEntry(
                    emoji = "👤",
                    label = "저장된 사용자 성향 (Gemini에 전달됨)",
                    content = buildString {
                        appendLine("참가자: ${userStatus?.participants?.joinToString(", ").takeIf { !it.isNullOrBlank() } ?: "없음"}")
                        appendLine("선호/불호: ${userStatus?.preferences?.joinToString(", ").takeIf { !it.isNullOrBlank() } ?: "없음"}")
                        append("가능 일정: ${userStatus?.availability?.joinToString(", ").takeIf { !it.isNullOrBlank() } ?: "없음"}")
                    }
                )

                val tracker = object : AssistantEventTracker {
                    override fun onEvent(event: AssistantEvent) {
                        _agentProgress.value = when (event) {
                            is AssistantEvent.OrchestrationStarted  -> "대화 내용을 분석하고 있습니다..."
                            is AssistantEvent.MembersScoped         -> "현재 멤버의 대화만 추렸습니다..."
                            is AssistantEvent.ComplaintsApplied     -> "불만을 남긴 장소를 제외했습니다..."
                            is AssistantEvent.ContextClassified     -> "모임 성격을 파악했습니다: ${event.label}"
                            is AssistantEvent.CriteriaWeighted      -> "이 상황에 맞는 판단 기준을 세웠습니다..."
                            is AssistantEvent.GemmaSummaryCompleted -> "핵심 내용을 추출했습니다. 클라우드에 연결 중..."
                            is AssistantEvent.SieveNormalized       -> "요청을 정해진 형식으로 정리했습니다..."
                            is AssistantEvent.PlacesRanked          -> "후보를 기준별로 비교하고 있습니다..."
                            is AssistantEvent.MetricsRecorded       -> "결과 품질을 기록했습니다."
                            is AssistantEvent.PromptGenerated       -> "AI에게 질문을 전달하고 있습니다... (시도 ${event.attempt})"
                            is AssistantEvent.ToolCalled            -> when (event.name) {
                                "getWeather"  -> "날씨를 확인하고 있습니다..."
                                "searchPlace" -> "주변 장소를 검색하고 있습니다..."
                                else          -> "정보를 수집하고 있습니다..."
                            }
                            is AssistantEvent.JsonParsed            -> "추천 결과를 정리하고 있습니다..."
                            is AssistantEvent.GuardrailEvaluated    -> if (event.passed)
                                "추천 결과를 검증했습니다."
                            else
                                "결과를 다듬고 있습니다... (시도 ${event.attempt})"
                            is AssistantEvent.ReflectionEvaluated   -> if (event.passed)
                                "취향 제약을 점검했습니다."
                            else
                                "싫어하시는 요소를 발견해 다시 추천합니다... (시도 ${event.attempt})"
                            is AssistantEvent.OrchestrationFinished -> if (event.success) "완료!" else "분석을 마쳤습니다."
                        }

                        val entry: AssistantDebugEntry? = when (event) {
                            is AssistantEvent.MembersScoped ->
                                AssistantDebugEntry("👥", "현재 멤버 기준", buildString {
                                    appendLine("멤버 ${event.memberCount}명 · 나간 사람 ${event.departedSenders}명의 메시지 ${event.droppedMessages}건 제외")
                                    append(
                                        if (event.profileUsed) "저장된 성향 사용"
                                        else "저장된 성향 미사용 — 나간 멤버가 섞였을 수 있어 재구성 전까지 쓰지 않음"
                                    )
                                })
                            is AssistantEvent.ContextClassified ->
                                AssistantDebugEntry("🧭", "상황 분류 (온디바이스 — 원문은 기기 안에서만 읽음)", buildString {
                                    appendLine("판정: ${event.label} (${event.context})")
                                    appendLine("신뢰도: ${"%.1f".format(event.confidence * 100)}%")
                                    if (event.signals.isNotEmpty()) appendLine("근거 키워드: ${event.signals.joinToString(", ")}")
                                    append("차순위 후보: ${event.runnerUp ?: "없음"}")
                                })
                            is AssistantEvent.CriteriaWeighted ->
                                AssistantDebugEntry("⚖️", "AHP 판단 기준 가중치 — ${event.context}", buildString {
                                    event.weights.forEachIndexed { i, (label, w) ->
                                        appendLine("${i + 1}. $label ${"%.1f".format(w * 100)}%")
                                    }
                                    appendLine("일관성 비율 CR=${"%.4f".format(event.cr)} (임계 0.10, ${if (event.consistent) "유효" else "기각"})")
                                    append(
                                        if (event.learnedDeltas > 0)
                                            "지난 피드백 학습 반영 ${event.learnedDeltas}건" +
                                                if (event.droppedDeltas > 0) " (일관성 위반으로 ${event.droppedDeltas}건 기각)" else ""
                                        else "학습 보정 없음 — 상황 기본 가중치"
                                    )
                                })
                            is AssistantEvent.SieveNormalized ->
                                AssistantDebugEntry("🧱", "거름망 — 정형화된 요청 블록 (실제 전송분)", buildString {
                                    append(event.frame)
                                    if (event.missingSlots.isNotEmpty()) {
                                        appendLine()
                                        appendLine()
                                        append("⚠ 미확정 슬롯 ${event.missingSlots.size}개: ${event.missingSlots.joinToString(", ")}")
                                    }
                                })
                            is AssistantEvent.PlacesRanked ->
                                AssistantDebugEntry("📐", "AHP 종합 랭킹 (시도 ${event.attempt})", buildString {
                                    event.ranking.forEachIndexed { i, r -> appendLine("${i + 1}. $r") }
                                    append(if (event.changed) "→ 기준 가중치에 따라 순서를 재배열함" else "→ 원래 순서 유지")
                                })
                            is AssistantEvent.MetricsRecorded ->
                                AssistantDebugEntry("📈", "하네스 품질 지표", event.summary)
                            is AssistantEvent.GemmaSummaryCompleted ->
                                AssistantDebugEntry("🤖", "Gemma 온디바이스 요약 (원문 미전송)", buildString {
                                    append(event.summary)
                                    if (event.redactions > 0) {
                                        appendLine()
                                        appendLine()
                                        val detail = event.redactionsByCategory.entries
                                            .joinToString(", ") { "${it.key} ${it.value}건" }
                                        append("🛡 PII 스크러버: 클라우드 전송 직전 ${event.redactions}건 마스킹 ($detail)")
                                    }
                                })
                            is AssistantEvent.PromptGenerated ->
                                AssistantDebugEntry("📝", "Gemini 전달 프롬프트 (시도 ${event.attempt})", event.prompt)
                            is AssistantEvent.ToolCalled ->
                                AssistantDebugEntry("🔧", "도구 호출: ${event.name}", buildString {
                                    event.args.entries.forEach { (k, v) -> appendLine("▸ $k: $v") }
                                    appendLine()
                                    append("결과:\n${event.result}")
                                })
                            is AssistantEvent.JsonParsed ->
                                AssistantDebugEntry("📊", "Gemini 응답 JSON", event.rawJson)
                            is AssistantEvent.GuardrailEvaluated ->
                                AssistantDebugEntry(
                                    if (event.passed) "✅" else "❌",
                                    "Guardrail 검증 (시도 ${event.attempt})",
                                    buildString {
                                        append(if (event.passed) "통과 — 검증 완료" else "실패\n${event.feedback}")
                                        if (event.unknownCount > 0) append("\n⚠ 검증 불가 ${event.unknownCount}건 (장소 API 응답 없음)")
                                    }
                                )
                            is AssistantEvent.ReflectionEvaluated ->
                                AssistantDebugEntry(
                                    if (event.passed) "🪞" else "🚫",
                                    "Reflection 자기비평 (시도 ${event.attempt})",
                                    if (event.passed) "통과 — 사용자 제약(싫어요) 위반 없음"
                                    else "제약 위반 감지:\n" + event.violations.joinToString("\n") { "• $it" }
                                )
                            else -> null
                        }
                        if (entry != null) _debugLog.value = _debugLog.value + entry
                    }
                }

                when (val result = agentOrchestrator.orchestrate(
                    roomId = roomId,
                    messages = msgs,
                    userStatus = userStatus,
                    eventTracker = tracker,
                    memberIds = memberIds,
                )) {
                    is OrchestratorResult.Success -> {
                        ChatRepository.saveSummary(result.summary)
                        // Room 영속 — 앱 재시작 후에도 "지난 추천 보기"로 재확인 가능
                        summaryRepository.save(result.summary)
                        // 이 방을 "추천받은 방"으로 표시 → 다음 재진입 시 후기 팝업 트리거 근거
                        feedbackRepository.markRecommended(roomId)
                        _summaryState.value = SummaryState.Success(result.summary)
                        FcmService.showAnalysisDoneNotification(
                            getApplication<MoimApp>().applicationContext, roomId, success = true
                        )
                        Log.d(TAG, "요약 완료 ✓ — Guardrail 통과 시도: ${result.attempts}회")
                    }
                    is OrchestratorResult.Failed -> {
                        _summaryState.value = SummaryState.Error(result.reason)
                        FcmService.showAnalysisDoneNotification(
                            getApplication<MoimApp>().applicationContext, roomId, success = false
                        )
                        Log.w(TAG, "요약 실패 — ${result.attempts}회 시도: ${result.reason}")
                    }
                }
            } catch (e: Exception) {
                _summaryState.value = SummaryState.Error(e.message ?: "알 수 없는 오류가 발생했습니다")
                FcmService.showAnalysisDoneNotification(
                    getApplication<MoimApp>().applicationContext, roomId, success = false
                )
                Log.e(TAG, "summarize 예외", e)
            }
        }
    }

    fun markAsRead() {
        viewModelScope.launch { ChatRepository.updateLastReadTime(roomId) }
    }

    fun resetSummaryState() { _summaryState.value = SummaryState.Idle }

    fun leaveRoom() {
        viewModelScope.launch {
            _leaveState.value = LeaveState.Loading
            try {
                ChatRepository.leaveRoom(roomId)
                _leaveState.value = LeaveState.Done
            } catch (e: Exception) {
                Log.e(TAG, "leaveRoom 실패", e)
                _leaveState.value = LeaveState.Error(e.message ?: "방 나가기 실패")
            }
        }
    }

    fun resetLeaveError() { _leaveState.value = LeaveState.Idle }

    // ── 선제형 LangChain Deep Agents 연동 (모이미 프라이버시 방화벽 + HITL) ──────

    private fun observeIncomingMessages(msgs: List<Message>) {
        if (!proactiveHistoryPrimed) {
            msgs.forEach { seenProactiveMsgIds += it.id }
            proactiveHistoryPrimed = true
            val latest = msgs.lastOrNull() ?: return
            // 초기 과거 대화는 장부 백필(is_backfill=true)로 조용히 저장만
            observeProactiveEvent(
                eventId = latest.id,
                source = "chat",
                rawText = latest.content,
                isBackfill = true,
                allMsgs = msgs,
            )
            return
        }
        val newlyArrived = msgs.filter { it.id !in seenProactiveMsgIds }
        if (newlyArrived.isEmpty()) return
        newlyArrived.forEach { seenProactiveMsgIds += it.id }
        val latest = newlyArrived.last()
        if (latest.content.startsWith("[모이미 공지]")) return
        observeProactiveEvent(
            eventId = latest.id,
            source = "chat",
            rawText = latest.content,
            isBackfill = false,
            allMsgs = msgs,
        )
    }

    fun injectWeatherAlertDemo() {
        val id = "ev_weather_${System.currentTimeMillis()}"
        observeProactiveEvent(
            eventId = id,
            source = "weather",
            rawText = "모임 당일 강수확률 80% 호우 특보 — 야외 일정 진행 어려움, 실내 대안 필요",
            isBackfill = false,
            allMsgs = messages.value,
        )
    }

    fun injectPlaceClosedDemo() {
        val id = "ev_place_${System.currentTimeMillis()}"
        observeProactiveEvent(
            eventId = id,
            source = "place",
            rawText = "기존 모임 후보 장소가 임시 휴무/폐업(CLOSED)으로 확인되어 대체 장소가 필요합니다.",
            isBackfill = false,
            allMsgs = messages.value,
        )
    }

    fun dismissProactiveState() {
        _proactiveState.value = ProactiveAgentState.Idle
    }

    private fun observeProactiveEvent(
        eventId: String,
        source: String,
        rawText: String,
        isBackfill: Boolean,
        allMsgs: List<Message>,
    ) {
        viewModelScope.launch {
            if (!isBackfill) {
                _proactiveState.value = ProactiveAgentState.Checking("Deep Agents가 상황을 점검하고 있어요...")
            }
            try {
                val userStatus = runCatching { userStatusRepository.getStatus(roomId) }.getOrNull()
                val reviews = runCatching { feedbackRepository.loadAll() }.getOrDefault(emptyList())
                val knownNames = buildList {
                    userStatus?.participants?.let { addAll(it) }
                    allMsgs.map { it.senderName }.forEach { if (it.isNotBlank()) add(it) }
                    auth.currentUser?.displayName?.let { add(it) }
                }.distinct()

                val resp = DeepAgentBridgeService.observe(
                    roomId = roomId,
                    roomName = room.value?.name ?: "모임방",
                    roomStatus = "OPEN",
                    userId = currentUid ?: "mobile_user",
                    userName = auth.currentUser?.displayName ?: "나",
                    eventId = eventId,
                    source = source,
                    rawText = rawText,
                    knownNames = knownNames,
                    isBackfill = isBackfill,
                    userStatus = userStatus,
                    recentMessages = allMsgs,
                    calendarEvents = CalendarRepository.events.value,
                    pastReviews = reviews,
                )
                _latestProactiveGates.value = resp.gates
                when (resp.finalStatus) {
                    "SILENT" -> {
                        val silentReason = resp.gates.lastOrNull()?.reason ?: "개입 불필요 — 침묵 유지"
                        _proactiveState.value = ProactiveAgentState.Silent(
                            reason = silentReason,
                            llmCalls = resp.llmCallCount,
                            gates = resp.gates,
                        )
                    }
                    "PENDING_APPROVAL" -> {
                        val proposal = resp.proposal
                        if (proposal != null) {
                            _proactiveState.value = ProactiveAgentState.ProposalReady(proposal, resp.gates)
                        } else {
                            _proactiveState.value = ProactiveAgentState.Silent("산출물 없음", resp.llmCallCount, resp.gates)
                        }
                    }
                    else -> {
                        _proactiveState.value = ProactiveAgentState.Silent(resp.finalStatus, resp.llmCallCount, resp.gates)
                    }
                }
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (e: Exception) {
                Log.w(TAG, "선제 에이전트 점검 실패 (서버 미연결 등)", e)
                if (!isBackfill) {
                    _proactiveState.value = ProactiveAgentState.Error(
                        "Deep Agent 서버 연결 대기 중 (${e.message ?: "연결 확인"})"
                    )
                }
            }
        }
    }

    fun approveProactiveProposal() {
        val current = (_proactiveState.value as? ProactiveAgentState.ProposalReady)?.proposal ?: return
        _proactiveState.value = ProactiveAgentState.Checking("승인 반영 중...")
        viewModelScope.launch {
            try {
                val resp = DeepAgentBridgeService.decideHitl(
                    runId = current.runId,
                    roomId = roomId,
                    decision = "approve",
                )
                _latestProactiveGates.value = resp.gates
                applyApprovedProposalToApp(current, current.scheduleDiff?.newStart, current.noticeDraft)
                _proactiveState.value = ProactiveAgentState.ActionCompleted(
                    message = "승인 완료! 단톡방 공지 및 캘린더에 반영했어요.",
                    gates = resp.gates,
                )
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (e: Exception) {
                _proactiveState.value = ProactiveAgentState.Error(e.message ?: "승인 처리 실패")
            }
        }
    }

    fun editProactiveProposal(editedStart: String, editedNotice: String) {
        val current = (_proactiveState.value as? ProactiveAgentState.ProposalReady)?.proposal ?: return
        _proactiveState.value = ProactiveAgentState.Checking("수정 사항 반영 중...")
        viewModelScope.launch {
            try {
                val resp = DeepAgentBridgeService.decideHitl(
                    runId = current.runId,
                    roomId = roomId,
                    decision = "edit",
                    editedStart = editedStart,
                    editedNotice = editedNotice,
                )
                _latestProactiveGates.value = resp.gates
                applyApprovedProposalToApp(current, editedStart.ifBlank { current.scheduleDiff?.newStart }, editedNotice.ifBlank { current.noticeDraft })
                _proactiveState.value = ProactiveAgentState.ActionCompleted(
                    message = "수정 승인 완료! 조정된 시간·공지를 반영했어요.",
                    gates = resp.gates,
                )
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (e: Exception) {
                _proactiveState.value = ProactiveAgentState.Error(e.message ?: "수정 처리 실패")
            }
        }
    }

    fun rejectProactiveProposal(reason: String) {
        val current = (_proactiveState.value as? ProactiveAgentState.ProposalReady)?.proposal ?: return
        _proactiveState.value = ProactiveAgentState.Checking("거절 및 선호 학습 중...")
        viewModelScope.launch {
            try {
                val resp = DeepAgentBridgeService.decideHitl(
                    runId = current.runId,
                    roomId = roomId,
                    decision = "reject",
                    note = reason.ifBlank { "다른 대안 선호" },
                )
                _latestProactiveGates.value = resp.gates
                if (resp.updatedPreferences.isNotEmpty()) {
                    val existing = runCatching { userStatusRepository.getStatus(roomId) }.getOrNull()
                    val merged = ((existing?.preferences ?: emptyList()) + resp.updatedPreferences).distinct()
                    userStatusRepository.upsert(
                        UserStatusEntity(
                            roomId = roomId,
                            participants = existing?.participants ?: emptyList(),
                            preferences = merged,
                            availability = existing?.availability ?: emptyList(),
                            sourceMemberIds = existing?.sourceMemberIds ?: emptyList(),
                        )
                    )
                }
                _proactiveState.value = ProactiveAgentState.ActionCompleted(
                    message = "거절 완료(톡방·캘린더 미변경). 새 취향을 Room DB에 저장했어요.",
                    gates = resp.gates,
                )
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (e: Exception) {
                _proactiveState.value = ProactiveAgentState.Error(e.message ?: "거절 처리 실패")
            }
        }
    }

    private suspend fun applyApprovedProposalToApp(
        proposal: ProactiveProposal,
        finalStart: String?,
        finalNotice: String,
    ) {
        val senderName = auth.currentUser?.displayName ?: "나"
        ChatRepository.sendMessage(roomId, "[모이미 공지]\n$finalNotice", senderName)

        val diff = proposal.scheduleDiff
        val topPlace = proposal.places.firstOrNull()
        val dateStr = diff?.newDate?.takeIf { it.isNotBlank() } ?: java.time.LocalDate.now().plusDays(2).toString()
        val timeStr = finalStart?.takeIf { it.isNotBlank() } ?: "18:00"
        val placeName = diff?.newLocation?.takeIf { it.isNotBlank() } ?: topPlace?.name.orEmpty()
        CalendarRepository.addEvent(
            CalendarEvent(
                title = "${room.value?.name ?: "모임"} (${placeName.ifBlank { "대안 확정" }})",
                date = dateStr,
                time = timeStr,
                location = placeName,
                note = proposal.headline,
                roomId = roomId,
                placeName = placeName,
                placeAddress = topPlace?.address.orEmpty(),
                category = "모임",
            )
        )
        ChatRepository.saveSummary(proposal.summary)
        summaryRepository.save(proposal.summary)
    }
}
