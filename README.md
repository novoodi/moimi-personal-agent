# 모이미 퍼스널 에이전트 (Moimi Proactive)

> **2026 LangChain Personal Agent Hackathon (AIFactory #9326)** 출품작 · **MIT License**  
> **🌐 라이브 공개 베타 데모**: https://moimi-personal-agent-production.up.railway.app ([`/health`](https://moimi-personal-agent-production.up.railway.app/health))  
> *“내가 매번 묻지 않아도 무엇을 해야 하는지 알아차리고, 실제로 도움이 되는 다음 단계까지 준비하되 — 새 정보가 없으면 조용히 있고, 외부 반영은 반드시 승인 후에만 실행한다.”*

---

## 1. 프로젝트 개요 (Android 온디바이스 모이미 × Python LangChain Deep Agents)

기존 모임 AI 비서 **모이미(Moimi)** Android 앱(`morimi-android/`, `D:\gemma4` `gemma4_V2` 기반)의 온디바이스 프라이버시 방화벽(`Gemma 4` + `PiiScrubber.kt` + `EmbeddingGemma` 후기 RAG + Room DB)을 유지한 채, 백엔드 두뇌를 **Python `LangChain Deep Agents` (`deepagents`) 기반 선제형(Proactive) 퍼스널 에이전트**와 결합한 하이브리드 시스템입니다.

```text
📱 morimi-android (Android 앱 — 온디바이스 Edge)
   · PiiScrubber.kt 실명·연락처 마스킹 (원문 미전송)
   · 새 메시지·호우 특보·장소 휴무 자동 감지 → /api/mobile/observe
   · 채팅방 상단 선제 제안 카드 + [승인] [수정] [거절+학습] HITL UI
          │
          ▼
🧠 src/moimi_agent (Python LangChain Deep Agents 서버)
   · Gate 1~2: 리비전 장부 + 잡담/기해결 LLM 0회 침묵
   · Gate 3~4: 2단 라우터 → create_deep_agent (읽기 전용 도구 6종)
   · Gate 5~6: Guardrail/Reflection/Evidence 검증 + HITL interrupt_on + LangSmith
          │
          ▼
🖥️ Astryx 웹 채팅앱 (http://127.0.0.1:8001, web-ui/ → src/moimi_agent/web/static)
   · 공개 데모 방(로그인 없이 즉시 체험) + 간편 로그인 · Google OAuth · 카카오 OAuth 2.0 기반 비공개 모임방(`?join=` 초대 전용 격리)
   · SQLite 영속 모임방(`data/moimi_app.db`) + 새 모임방 생성 + `내 모임방` / 접이식 `체험용 데모 방` + WebSocket 실시간 동기화
   · `내 취향 · 고정 일정` 프로필 설정 모달(닉네임·취향·고정 일정 통합 관리) + Open-Meteo 무키 실기상 예보 · 인라인 HITL 승인 카드
   · `AI 분석` 버튼으로 열고 닫는 토글형 우측 검증 패널(기본 닫힘; 결과물·HITL / 6단 관문 / A/B 비교) + `Dockerfile` 원클릭 배포 지원
```

### 핵심 특징 (심사 기준 100점 대응)
- **실제 유용성 (30점)**: 단톡방 일정 충돌·3일 내 악천후·예약 장소 폐업 감지 시 **① Before/After Diff 일정표 + ② 3-상태 검증 대안 장소 카드 + ③ 복사 가능한 단톡방 공지 초안** 3종 세트를 준비합니다.
- **판단 정확성 (25점)**: 리비전 장부(`LedgerStore`) + 원본 재확인(`recheck_origin`) + 사전 차단(`PreFilter`)으로 **초기 백필·잡담·중복·기해결 사안은 LLM 호출 0회로 침묵(`SILENT`)**합니다.
- **작업 완수 (20점)**: `create_deep_agent` + 읽기 전용 도구 6종 + 서버 3중 검증 루프(`EvidenceChecker` · `Guardrail` · `Reflection`)를 거치며, `gemini` / `anthropic` / `openai` / 오프라인 `scripted` 모드로 심사위원 환경에서 100% 재현됩니다. (`s01`의 `CLOSED` → `OPEN` 자가 교정 루프는 `scripted` 모드와 E2E 테스트에서 결정적으로 검증되며, 라이브 Gemini 실행은 1차에 바로 `OPEN` 장소로 수렴합니다.)
- **개인화 (15점)**: 사용자 선호(`좋아요:`/`싫어요:`), 이동수단(`transit`/`car`), 최대 이동시간, 고정 일정, 과거 모임 후기를 바꾸면 동일 이벤트에서 다른 시간·장소 대안이 도출됩니다.
- **통제 · 추적 (10점)**: `interrupt_on` + `InMemorySaver` 기반 **승인(`approve`) · 수정(`edit`) · 거절(`reject`)** HITL 통제를 강제하며, 거절 사유는 `UserProfile.preferences`에 자동 학습됩니다.

---

## 2. 6단 판단 관문 아키텍처

1. **Gate 1 — 수집 · 리비전 장부 (`LedgerStore`)**: `is_backfill=True`, 동일 해시 재수집, 타 채널 중복 사안은 `SILENT` (LLM 0회)
2. **Gate 2 — 원본 재확인 · 사전 차단 · `PiiScrubber`**: `CONFIRMED_LOCKED` 상태면 `SILENT_RESOLVED`, 잡담/단순 공유는 `SILENT_PREFILTER`, 실명·연락처·이메일 마스킹 및 `<untrusted_data>` 인젝션 격리
3. **Gate 3 — 72시간 이어보기 · 2단 LLM 라우터 (`TwoTierRouter`)**: 최근 72시간 대화+알림을 결합해 `SILENT` / `DIGEST` / `ESCALATE_DEEP_AGENT` 분기
4. **Gate 4 — `LangChain Deep Agents` 실행**: `create_deep_agent`가 읽기 전용 도구 6종(`read_chat_thread`, `read_calendar_events`, `read_user_profile`, `search_past_reviews`, `check_weather_forecast`, `search_and_verify_places`) 조회 후 산출물 패키지 생성
5. **Gate 5 — 모이미 3중 서버 검증 (최대 3회 자가수정)**:
   - `EvidenceChecker`: 원문 `source_id` 근거 대조 (근거 없으면 `SILENT_UNGROUNDED`)
   - `GuardrailService`: `OPEN` / `CLOSED` / `UNKNOWN` 3-상태 검증 (`CLOSED` 감지 시 재시도, `UNKNOWN`은 정직하게 배지 표시)
   - `ReflectionService`: `싫어요:` 토큰 · 이동시간 상한 · 자차 주차 · 고정일정+30분 이동버퍼 충돌 검사
6. **Gate 6 — 배치 전달 · HITL 승인 게이트**: `commit_calendar_change` / `finalize_group_notice`는 `interrupt_on`으로 일시정지 → 사용자 승인/수정 시에만 외부 상태 반영

---

## 3. 심사위원 빠른 재현 가이드 (1분 실행)

> **API 키 안전 안내**: 본 저장소에는 개인 API 키(`.env`, `local.properties`, `google-services.json`)가 전혀 포함되어 있지 않습니다. 심사 시 운영진/심사위원 보유 키 1종을 `.env`에 넣거나, 키 없이 오프라인 `scripted` 모드로 즉시 재현할 수 있습니다.

### 환경 설치 (`uv` + Python 3.12+)
```bash
git clone https://github.com/novoodi/moimi-personal-agent.git
cd moimi-personal-agent
uv sync --extra dev
cp .env.example .env
```

### LLM 키 설정 (`LLM_MODE=auto` 자동 감지)
`.env`에 아래 **셋 중 아무 키나 1개**를 넣으면 해당 프로바이더의 경량 라우터 + 상위 Deep Agent 모델이 자동 선택됩니다. (`429`/`503`/`504`/타임아웃 시 동일 프로바이더 하위 모델 → 오프라인 `scripted` 순으로 자동 페일오버)

| 넣는 키 | 자동 선택 모델 (`LOW_END` / `HIGH_END`) |
|---|---|
| `GEMINI_API_KEY` (또는 `GOOGLE_API_KEY`) | `google_genai:gemini-3.5-flash-lite` / `google_genai:gemini-3.5-flash` |
| `ANTHROPIC_API_KEY` | `anthropic:claude-3-5-haiku-latest` / `anthropic:claude-3-5-sonnet-latest` |
| `OPENAI_API_KEY` | `openai:gpt-4o-mini` / `openai:gpt-4o` *(선택: `uv sync --extra openai`)* |
| **키 없음 (또는 `--llm scripted`)** | 내장 `ScriptedDeepAgentChatModel` — `create_deep_agent`·6개 도구·HITL 인터럽트 오프라인 재현 |

### 1) 단위 & E2E 통합 테스트 실행 (28건)
```bash
uv run pytest -v
```

### 2) 6종 골든 시나리오 일괄 실행 & 핵심 실행 기록 생성
```bash
uv run moimi-agent run-all
```
- 실행 결과: [`runs/golden_execution_report.md`](runs/golden_execution_report.md) 및 `runs/golden/*.json` (총 8건: `s05` 거절·재실행 분리 + `s06` A/B 포함) 생성

### 3) 개인화 A/B 비교 및 Astryx 웹 콘솔 실행
```bash
# 개인화 A/B 비교 (s06: 대중교통 vs 자차+주차후기)
uv run moimi-agent ab-test

# Astryx 디자인 시스템 3단 웹 채팅앱 + Android 백엔드 서버 (http://127.0.0.1:8001)
uv run moimi-agent serve --port 8001

# Docker 클라우드 배포 (Cloud Run / Railway / Fly.io)
docker build -t moimi-personal-agent .
docker run -p 8001:8001 -e GEMINI_API_KEY=... moimi-personal-agent
```

### 4) Railway 공개 베타 배포 (`*.up.railway.app` 기본 도메인)
1. [Railway](https://railway.app)에서 **New Project → Deploy from GitHub repo** → `novoodi/moimi-personal-agent` 선택 (`railway.toml` + `Dockerfile` 자동 인식)
2. **Volume 추가**: Mount Path `/app/data` 연결 (SQLite 영속 유지)
3. **Variables 추가**: `GEMINI_API_KEY` (선택: `KAKAO_REST_API_KEY`, `LANGSMITH_API_KEY`) 입력 — 일일 LLM 상한(`200회/일`) 및 IP 분당 제한(`15회/분`)이 기본 적용됩니다.
4. **Settings → Networking → Generate Domain** 클릭 시 `*.up.railway.app` 공개 베타 URL 즉시 발급

### 5) Android 모이미 앱(`morimi-android`) 연동 실행
- **에뮬레이터(`Galaxy_S25_Ultra`)**: 앱이 `http://10.0.2.2:8001`로 자동 연결됩니다.
- **실기기(USB 연결)**: `adb reverse tcp:8001 tcp:8001` 실행 시 앱이 `http://127.0.0.1:8001`로 자동 연결됩니다.
- **APK 빌드**: `morimi-android\gradlew.bat -p morimi-android testDebugUnitTest assembleDebug`

---

## 4. 제출물 문서 안내 (MIT License)
- [`LICENSE`](LICENSE) — MIT 오픈소스 라이선스
- [`docs/Moimi_Proactive_Proposal_10p.pdf`](docs/Moimi_Proactive_Proposal_10p.pdf) — 제출용 10쪽 설명서 최종 PDF (실제 캡처·아키텍처·LangSmith 포함)
- [`docs/PROPOSAL_10P_DRAFT.md`](docs/PROPOSAL_10P_DRAFT.md) — 제출용 10쪽 설명서 블루프린트 (Page 1~10)
- [`docs/DEMO_VIDEO_SCRIPT.md`](docs/DEMO_VIDEO_SCRIPT.md) — 3분 시연 영상 대본
- [`docs/ARCHITECTURE_AND_SCOPE.md`](docs/ARCHITECTURE_AND_SCOPE.md) — Deep Agents 담당 단계 · 기존 모이미 자산 vs 신규 구현 범위 · 알려진 한계
- [`runs/golden_execution_report.md`](runs/golden_execution_report.md) — 핵심 실행 기록 6종(8건: 행동·침묵·거절·재학습·개인화 A/B)
