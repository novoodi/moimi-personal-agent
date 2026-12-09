# 아키텍처 및 구현 범위 요약 (Deliverable #5)

## 1. LangChain Deep Agents가 수행한 단계

본 프로젝트에서 `deepagents.create_deep_agent`는 **Gate 4(심층 판단 및 대안 패키지 구성)와 Gate 6(HITL 승인 인터럽트 제어)**의 핵심 엔진을 담당합니다.

1. **도구 기반 컨텍스트 수집 (`read_only` 6종)**
   - `read_chat_thread` → PII 마스킹 및 `<untrusted_data>` 격리된 최근 72시간 대화 조회
   - `read_calendar_events` → 현재 모임 일정 및 사용자 고정 일정 조회
   - `read_user_profile` → 목표, `좋아요`/`싫어요` 선호, 이동수단, 최대 이동시간 조회
   - `search_past_reviews` → 과거 모임 후기 시맨틱-하이브리드 검색
   - `check_weather_forecast` → 모임 날짜 기상 예보 조회
   - `search_and_verify_places` → 후보 장소 영업 여부(`OPEN`/`CLOSED`/`UNKNOWN`)·이동시간·주차 조회
2. **구조화된 산출물 패키지 생성 (`<prepared_package>`)**
   - 변경 전/후 `ScheduleDiff`, 검증된 추천 장소, 단톡방 공지 초안, 원문 `Citation` 생성
3. **서버 3중 검증 피드백 루프 (`Gate 5`)**
   - `EvidenceChecker` · `GuardrailService` · `ReflectionService`가 위반을 감지하면 `[SERVER_VERIFICATION_RETRY]` 피드백과 함께 `Command(resume={"decisions": [{"type": "reject", ...}]})`로 Deep Agent가 최대 3회 자가 수정
4. **승인 게이트 제어 (`HumanInTheLoopMiddleware`)**
   - `interrupt_on={"commit_calendar_change": True, "finalize_group_notice": True}` 설정으로 외부 영향 도구 실행 직전 LangGraph 체크포인터에서 정지
   - 사용자의 `approve` / `edit` / `reject` 결정에 따라 반영하거나 취소 후 선호 프로필 학습
5. **멀티 프로바이더 지원 및 429/503/504 페일오버**
   - 심사위원이 `.env`에 제공한 API 키(`GEMINI_API_KEY` / `ANTHROPIC_API_KEY` / `OPENAI_API_KEY`)를 자동 감지해 `init_chat_model`을 바인딩하며, 요청 타임아웃(`15s~30s`) 및 `429`/`503`/`504` 발생 시 동일 프로바이더 하위 모델 → 오프라인 `scripted`로 자동 페일오버합니다.

---

## 2. 기존 자산 vs 이번 해커톤 신규 구현 범위

| 구분 | 모듈 / 파일 | 출처 및 역할 |
|---|---|---|
| **기존 자산 (Android 모이미 앱)** | `morimi-android/` (`D:\gemma4` `gemma4_V2` 기반) | 온디바이스 Gemma 4, EmbeddingGemma RAG, `PiiScrubber.kt`, Room DB, Compose 톡방·캘린더 UI + **신규 `DeepAgentBridgeService.kt` 및 선제형 HITL 배너 추가** |
| **신규 구현 (모바일 브리지)** | `src/moimi_agent/web/mobile_bridge.py` | Android 앱의 마스킹된 대화·일정·후기·선호를 받아 `Deep Agents` 6단 관문과 HITL을 실행하는 `/api/mobile/observe` · `/api/mobile/hitl` |
| **기존 자산 (모이미 Kotlin → Python 포팅)** | `src/moimi_agent/gates/pii_scrubber.py` | 모이미 `PiiScrubber.kt`의 이메일·전화·한국어 조사 경계 실명 마스킹·호칭 백스톱 로직 포팅 (+ 인젝션 탐지·격리 확장) |
| **기존 자산 (포팅)** | `src/moimi_agent/harness/guardrail.py` | 모이미 `GuardrailService.kt` + `KakaoLocalService.kt`의 `OPEN`/`CLOSED`/`UNKNOWN` 3-상태 검증 및 fail-open 제거 로직 포팅 |
| **기존 자산 (포팅 + 확장)** | `src/moimi_agent/harness/reflection.py` | 모이미 `ReflectionService.kt`의 정밀도 우선 `싫어요:` 불호 검출 포팅 + 이동시간 상한·자차 주차·고정일정+30분 버퍼 충돌 검사 신규 확장 |
| **기존 자산 (경량 포팅)** | `src/moimi_agent/harness/review_rag.py` | 모이미 `FeedbackRetriever`의 후기 검색 개념을 무거운 네이티브 모델 없이 즉시 재현 가능한 문자 n-gram/TF-IDF 코사인 검색으로 구현 |
| **신규 구현** | `src/moimi_agent/gates/ledger.py` | SQLite 리비전 장부 — 백필(`SILENT_BACKFILL`), 해시 불변(`SILENT_UNCHANGED`), 타 채널 중복(`SILENT_DUPLICATE_FACT`) 차단 |
| **신규 구현** | `src/moimi_agent/gates/prefilter.py` | 원본 재확인(`SILENT_RESOLVED`) 및 잡담·단순 공유 차단(`SILENT_PREFILTER`, LLM 0회) |
| **신규 구현** | `src/moimi_agent/harness/evidence_checker.py` | LLM이 생성한 `Citation`이 실제 원문·도구 결과에 존재하는지 검증, 근거 부족 시 `SILENT_UNGROUNDED` 전환 |
| **신규 구현** | `src/moimi_agent/agent/router.py` | 72시간 대화+알림 이어보기(`ContextStitcher`) · 2단 LLM 라우터(`SILENT` / `DIGEST` / `ESCALATE`) · 타임아웃 페일오버 |
| **신규 구현** | `src/moimi_agent/agent/orchestrator.py` & `tools.py` | `create_deep_agent` 오케스트레이션, 6개 읽기 전용 도구 + 2개 HITL 승인 게이트 도구, `DIGEST_READY` 정기 브리핑 큐, `max_llm_calls_per_event` 상한 가드, 429/503/504 페일오버, 거절 사유 선호 학습 루프 |
| **신규 구현** | `src/moimi_agent/agent/scripted_llm.py` | 오프라인 100% 재현용 `ScriptedDeepAgentChatModel(BaseChatModel)` |
| **신규 구현 (Astryx 웹 채팅앱)** | `web-ui/`, `web/storage.py`, `web/ws_hub.py` | React 19 + TypeScript + Meta `@astryxdesign/core` v0.7.19 기반 소비자 중심 모임 메신저(SQLite 영속 모임방, 세션 인증 + Google/카카오 OAuth 2.0, 비공개 방 격리 및 `?join=` 초대 참여, `내 모임방` / 접이식 `체험용 데모 방`, `ProfileSettingsDialog` 닉네임·취향·고정일정 통합 관리, WebSocket 다인 실시간 동기화, Open-Meteo 실시간 날씨, 기본 닫힘 토글형 `AI 분석` 검증 패널, `Dockerfile`) |
| **신규 구현 (CLI & 테스트)** | `src/moimi_agent/cli.py`, `data/scenarios/`, `tests/` | 6종 골든 시나리오(8건 리포트), CLI(`run-all`, `ab-test`, `serve`), 단위·E2E 통합 테스트 28건 |

---

## 3. 알려진 한계점 (Known Limitations)

1. **카카오톡 공식 메신저 푸시 대신 자체 모이미 앱 브리지 + 로컬 재생 구조**: 카카오톡 개인 톡방 공식 API 제약으로 인해, 실시간 톡 감지는 자체 Android 앱(`morimi-android` → `/api/mobile/observe`)에서 동작하며 심사위원 재현은 로컬 JSON 이벤트 스트림(`fixture`) 및 기상청·카카오 로컬 `live` 어댑터로 제공합니다.
2. **외부 API 미설정·예보 범위 초과 시 `UNKNOWN` 처리**: `DATA_SOURCE_MODE=live`에서 `KAKAO_REST_API_KEY`가 없으면 fail-open으로 통과시키지 않고 `UNKNOWN`을 반환하며, `check_weather_forecast`는 무키 Open-Meteo 실기상 예보를 조회하되 예보 범위(약 16일) 초과나 네트워크 장애 시 거짓 정상 응답 대신 정직하게 `UNKNOWN`을 반환합니다.
3. **인메모리 체크포인터 사용**: 현재 `InMemorySaver`를 사용하여 프로세스 재시작 시 진행 중인 HITL 스레드 상태가 초기화됩니다(추후 `SqliteSaver` 교체로 즉시 영속화 가능).
4. **기초 단위 선제 판단(시간·날씨·장소)**: 다수 참여자 간 실시간 다중 투표 조율은 포함하지 않으며, 개인 기준의 일정·제약 충돌 및 대안 공지 초안 준비에 집중했습니다.
