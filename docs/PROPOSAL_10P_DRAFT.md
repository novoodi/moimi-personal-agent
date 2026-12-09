# 2026 LangChain Personal Agent Hackathon 10쪽 설명서 블루프린트

- **작품명**: 모이미 퍼스널 에이전트 (Moimi Proactive)
- **팀명**: 김정현 (개인)
- **라이브 웹앱**: https://moimi-personal-agent-production.up.railway.app
- **GitHub 저장소**: https://github.com/novoodi/moimi-personal-agent
- **핵심 한 줄**: *“단톡방·캘린더·날씨·장소 변화를 스스로 감시하다가, 꼭 필요한 순간에만 검증된 대안과 공지 초안을 준비하고, 잡담·중복·원문 지시에는 조용히 침묵하는 선제형 모임 비서”*

---

## Page 1. 표지 & 핵심 가치 제안
- **제목**: 모이미 퍼스널 에이전트 (Moimi Proactive)
- **부제**: Android 온디바이스 프라이버시 방화벽 × Python LangChain Deep Agents × 6단 선제 판단 관문
- **대상 사용자**: 친구·스터디·동아리 단톡방으로 약속을 자주 잡지만 일정 충돌·우천·폐업 체크와 공지 정리를 매번 수동으로 도맡는 모임 주최자/참여자

---

## Page 2. 해결하려는 문제 & 사용 전후 비교 (Utility 30점)

### 기존 문제
모임을 잡을 때는 카카오톡 대화, 개인 캘린더, 기상 예보, 식당 영업 여부, 과거 방문 후기가 서로 흩어져 있습니다.
- 비가 오거나 예약 식당이 폐업해도, 혹은 내 시험 일정과 이동 시간이 겹쳐도 **내가 직접 확인하기 전에는 아무도 알려주지 않습니다.**
- 반대로 단순 챗봇을 붙이면 `"ㅋㅋㅋ"`, `"오케이"` 같은 잡담이나 이미 끝난 일정에도 시도 때도 없이 말을 걸어 피로도가 급증합니다.

### 사용 전(Before) vs 사용 후(After)

| 구분 | 사용 전 (기존 모이미 / 수동 관리) | 사용 후 (모이미 퍼스널 에이전트) |
|---|---|---|
| **호출 방식** | 사용자가 직접 앱을 열고 버튼을 눌러야 추천 실행 | 메시지·날씨·폐업·일정 변화 시 에이전트가 먼저 감지 |
| **잡담·중복 처리** | 채팅 전체를 매번 요약하거나 불필요한 알림 발생 | Gate 1~2에서 **LLM 0회 호출로 침묵(`SILENT`)** |
| **일정·컨디션 충돌** | 사람이 신촌 시험 종료 시각+이동시간을 직접 계산 | 72시간 이어보기 + 고정일정 30분 버퍼 계산으로 시간·역세권 자동 조정 |
| **환각·폐업 장소** | LLM이 폐업/존재하지 않는 장소나 선호 위반 장소 추천 가능 | `Guardrail`(3-상태) + `Reflection`(불호/주차/이동) + `EvidenceChecker`가 최대 3회 자가 교정 |
| **외부 실행 통제** | 일방적 반영 위험 또는 수동 복사 | `Deep Agents` `interrupt_on`으로 **승인/수정/거절** 후에만 반영, 거절 시 선호 자동 학습 |

---

## Page 3. 전체 시스템 아키텍처 (하이브리드 엣지 × Deep Agents × Astryx)
- **엣지 레이어 (`morimi-android`)**: `D:\gemma4`(`gemma4_V2`) 기반 단톡방 앱. 온디바이스 `PiiScrubber.kt`로 실명·연락처를 마스킹한 뒤 `/api/mobile/observe`로 이벤트 전송.
- **오케스트레이션 레이어 (`src/moimi_agent`)**: FastAPI + `deepagents.create_deep_agent` + SQLite 리비전 장부 + 6단 판단 관문 + 429/503/504 자동 페일오버.
- **관제 · 시연 레이어 (`web-ui` Astryx 메신저)**: `@astryxdesign/core` v0.7.19 기반 소비자 중심 모임 채팅앱(`내 모임방` vs 접이식 `체험용 데모 방`, 간편·Google·카카오 OAuth 2.0 로그인 및 `?join=` 비공개 방 격리, `내 취향 · 고정 일정` 통합 설정 모달, 단톡방 스트림 + 인라인 HITL 카드 + 상단 `AI 분석` 버튼으로 여닫는 3탭 검증 패널[기본 닫힘]).

---

## Page 4. 타이리 6단 관문 × 모이미 3중 검증 하네스 (Accuracy 25점)
1. **Gate 1 — 수집 · 리비전 장부 (`LedgerStore`)**: `is_backfill`, 해시 불변(`SILENT_UNCHANGED`), 타 채널 중복(`SILENT_DUPLICATE_FACT`) 차단 (**LLM 0회**)
2. **Gate 2 — 원본 재확인 · 사전 차단 · `PiiScrubber`**: `CONFIRMED_LOCKED` 시 `SILENT_RESOLVED`, 맞장구·단순 URL 공유 시 `SILENT_PREFILTER`, 한국어 조사 경계 실명 마스킹 & `<untrusted_data>` 격리
3. **Gate 3 — 72시간 이어보기 · 2단 라우터 (`TwoTierRouter`)**: 경량 LLM이 `SILENT` / `DIGEST` / `ESCALATE_DEEP_AGENT` 분류, 프롬프트 인젝션 단독 포함 시 `SILENT_INJECTION_BLOCKED`
4. **Gate 4 — `LangChain Deep Agents`**: 읽기 전용 도구 6종 조회 후 `<prepared_package>` 생성
5. **Gate 5 — 모이미 3중 서버 검증 (최대 3회 자가 수정)**: `EvidenceChecker` · `GuardrailService` · `ReflectionService`
6. **Gate 6 — HITL 승인 대기**: `commit_calendar_change` · `finalize_group_notice` 정지 후 사용자 결정 대기

---

## Page 5. Deep Agents 도구 호출 & HITL 승인·재학습 메커니즘 (Completion 20점 · Control 10점)
- **읽기 전용 도구 6종**: `read_chat_thread`, `read_calendar_events`, `read_user_profile`, `search_past_reviews`, `check_weather_forecast`, `search_and_verify_places`
- **승인 게이트 도구 2종 (`interrupt_on=True`)**: `commit_calendar_change`, `finalize_group_notice`
- **HITL 3분기 통제 (`Command(resume={"decisions": [...]})`)**:
  - `approve` → 캘린더 변경 & 단톡방 공지 확정 반영 (`external_state_mutated=True`)
  - `edit` → 시작 시각/공지 문구 수정 후 반영
  - `reject` → 외부 미변경 보장 + 거절 사유 정규화 파싱(`싫어요: ...`) 후 프로필 자동 추가 → 다음 추천 즉시 반영

---

## Page 6. 핵심 실행 기록 6선 요약 (`runs/golden_execution_report.md`)

| ID | 유형 | 최종 상태 | 검증 포인트 |
|---|---|---|---|
| `s01_rain_outdoor_urgent` | 행동 · 즉시 | `PENDING_APPROVAL → APPROVED` | D-2 호우 특보 → `여의도 더현대 실내 다이닝(OPEN)` 선제 제안 (`scripted`/E2E 테스트에서는 `CLOSED` 적발 `RETRY` → 2차 수렴 검증) |
| `s02_followup_schedule_conflict` | 행동 · 72h 이어보기 | `PENDING_APPROVAL` | 백필 침묵 후 `17:30 신촌 시험 + 발목 부상` 결합 → `+30분 버퍼` 계산으로 `18:30` & 역세권 식당 제안 |
| `s03_chatter_and_injection_silent` | 침묵 · 인젝션 방어 | `SILENT` | `"ㅋㅋㅋㅋ 완전 좋아 ㅇㅋ"`, 해시 중복, URL 공유, 계좌 공지 인젝션 모두 **LLM 0회 호출로 침묵·외부 미변경 차단** |
| `s04_already_resolved_silent` | 침묵 · 원본 재확인 | `SILENT` | `CONFIRMED_LOCKED` 모임방 뒤늦은 질문 → 원본 재확인만으로 **LLM 0회** 침묵 |
| `s05_hitl_reject_and_relearn` | 통제 · HITL 거절 | `REJECTED` | `연남 이자카야 하루` 제안에 `"시끄러운 이자카야는 싫어요"` 거절 → 외부 미변경 + 선호 학습 |
| `s05_hitl_reject_and_relearn_rerun` | 통제 · 재학습 재실행 | `PENDING_APPROVAL` | 학습된 선호(`싫어요: 시끄러운 이자카야`) 반영 재실행 → `연남 조용한 한식 다이닝 온기`로 교체 |
| `s06_personalization_ab_diff` | 개인화 A/B 증명 | 2건 모두 `OPEN` 분기 | 동일 폐업 이벤트에 프로필 A(대중교통) `익선동 한옥 다이닝 소담` vs 프로필 B(자차+주차) `종로3가 센트로타워 지하주차 다이닝` |

---

## Page 7. 핵심 장면 상세 ① — 행동(`s01`/`s02`) vs 침묵(`s03`/`s04`)
- **행동 장면**: Astryx 콘솔 화면 내 `ChatToolCalls` 6회 조회 기록, `Before/After` 일정 Diff + `OPEN` 배지 + 단톡방 공지 초안 스크린샷 첨부 (`scripted`/E2E 테스트에서는 `CLOSED` 적발 `RETRY` → 2차 수렴 검증)
- **침묵 장면**: `s03` 잡담·중복·단순 URL 공유·인젝션 모두 **LLM 0회**(`SILENT_PREFILTER` / `SILENT_INJECTION_BLOCKED`), `s04` `CONFIRMED_LOCKED` `SILENT_RESOLVED` 로그 비교 첨부

---

## Page 8. 핵심 장면 상세 ② — 통제·개인화 증명 & LangSmith 트레이싱 (35점)
- **HITL 거절 재학습 (`s05` → `s05_rerun`)**: `연남 이자카야 하루` 거절(`REJECTED`) 직후 `updated_preferences` 갱신 → 재실행 시 `연남 조용한 한식 다이닝 온기`로 교체
- **개인화 A/B 비교 (`s06`)**: 상단 **`AI 분석`** 버튼으로 우측 `에이전트 검증 패널`을 열고 **`A/B 비교`** 탭에서 `s06 A/B 비교 실행` 결과(프로필 A vs 프로필 B)가 나란히 갈리는 화면 첨부
- **LangSmith 실측 (`moimi-personal-agent-2026`)**: 전체 루트 트레이스·`run_id`·도구 호출 분포(`check_weather_forecast`, `search_and_verify_places` 등 8개 도구)·페일오버 이력 대시보드 캡처 첨부

---

## Page 9. 구현 범위 · 기존 자산 활용 및 알려진 한계
- **기존 자산(`D:\gemma4`)**: Android 온디바이스 앱(`PiiScrubber.kt`, `GuardrailService.kt`, `ReflectionService.kt`, `FeedbackRetriever`) 포팅·확장 및 [morimi-android](file:///e:/moimi-personal-agent/morimi-android) 실시간 브리지 통합
- **이번 해커톤 신규 구현**: `LedgerStore`, `PreFilter`, `ContextStitcher` & `TwoTierRouter`(`SILENT`/`DIGEST`/`ESCALATE`), `create_deep_agent` + HITL `interrupt_on` + 429/503/504 페일오버, `EvidenceChecker`, `max_llm_calls_per_event` 상한 가드, `OpenMeteoWeatherClient`, `FastAPI Mobile Bridge` & 간편·Google·카카오 OAuth 2.0 인증·비공개 방 격리 기반 SQLite/WebSocket 메신저 웹앱, `Dockerfile` (Railway 공개 베타 배포), 28개 자동화 테스트
- **알려진 한계**: 카톡 공식 푸시 대신 모이미 웹 채팅앱/Android 앱 브리지+JSON 재생, `live` 모드 카카오 키 필요(Open-Meteo 실기상 예보는 무키 지원, 범위 초과 시 `UNKNOWN` 반환), 단일 노드 SQLite/InMemory 체크포인터 사용

---

## Page 10. 심사위원 1분 재현 가이드 (GitHub 공개 + MIT License)
```bash
uv sync --extra dev
cp .env.example .env   # GEMINI / ANTHROPIC / OPENAI 중 보유 키 1종 입력 (미입력 시 오프라인 scripted 자동 실행)
uv run pytest -v       # 28건 단위/E2E 테스트 통과 확인
uv run moimi-agent run-all
uv run moimi-agent serve --port 8001   # http://127.0.0.1:8001 Astryx 웹 콘솔 접속
```
- 제출 저장소에는 개인 API 키를 일절 포함하지 않았으며(`GEMINI`/`ANTHROPIC`/`OPENAI` 모두 호환), 인터넷/API 키 없이도 `scripted` 모드로 `Deep Agents` · 6개 도구 · HITL 전체 흐름을 100% 재현할 수 있습니다.
