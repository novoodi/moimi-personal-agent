# 모이미 퍼스널 에이전트 (Moimi Proactive)

> **2026 LangChain Personal Agent Hackathon (AIFactory #9326)** 출품작  
> *“내가 매번 묻지 않아도 무엇을 해야 하는지 알아차리고, 실제로 도움이 되는 다음 단계까지 준비하되 — 새 정보가 없으면 조용히 있고, 외부 반영은 반드시 승인 후에만 실행한다.”*

---

## 1. 프로젝트 개요

기존 모임 AI 비서 **모이미(Moimi)**의 결정론적 검증 하네스(`PiiScrubber`, 3-상태 `Guardrail`, 불호 위반 `Reflection`, 후기 `RAG`)를 **Python `LangChain Deep Agents` (`deepagents`) 기반 선제형(Proactive) 퍼스널 에이전트**로 발전시킨 프로젝트입니다.

### 핵심 특징 (심사 기준 100점 대응)
- **실제 유용성 (30점)**: 단톡방 일정 충돌·3일 내 악천후·예약 장소 폐업 감지 시 **① Before/After Diff 일정표 + ② 3-상태 검증 대안 장소 카드 + ③ 복사 가능한 단톡방 공지 초안** 3종 세트를 준비합니다.
- **판단 정확성 (25점)**: 리비전 장부(`LedgerStore`) + 원본 재확인(`recheck_origin`) + 사전 차단(`PreFilter`)으로 **초기 백필·잡담·중복·기해결 사안은 LLM 호출 0회로 침묵(`SILENT`)**합니다.
- **작업 완수 (20점)**: `create_deep_agent` + 읽기 전용 도구 6종 + 서버 3중 검증 루프(`EvidenceChecker` · `Guardrail` · `Reflection`)를 거치며, `scripted`/`gemini` 듀얼 모드로 심사위원 환경에서 100% 재현됩니다.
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

## 3. 빠른 재현 가이드 (3분 실행)

### 환경 설치 (`uv` + Python 3.12+)
```bash
git clone <REPO_URL> moimi-personal-agent
cd moimi-personal-agent
uv sync --extra dev
cp .env.example .env
```
- `.env`에 `GEMINI_API_KEY`를 설정하면 `LLM_MODE=auto`가 자동으로 실시간 Gemini를 사용하며, 키가 없거나 `--llm scripted`를 주면 내장 `ScriptedDeepAgentChatModel`이 `create_deep_agent`·6개 도구·HITL 인터럽트 전체를 오프라인으로 동일하게 재현합니다.

### 1) 단위 & E2E 통합 테스트 실행 (13건)
```bash
uv run pytest -v
```

### 2) 6종 골든 시나리오 일괄 실행 & 핵심 실행 기록 생성
```bash
uv run moimi-agent run-all
```
- 실행 결과: [`runs/golden_execution_report.md`](runs/golden_execution_report.md) 및 `runs/golden/*.json` 생성

### 3) 개인화 A/B 비교 및 웹 콘솔 실행
```bash
# 개인화 A/B 비교 (s06: 대중교통 vs 자차+주차후기)
uv run moimi-agent ab-test

# 1페이지 로컬 데모 웹 콘솔 (http://127.0.0.1:8000)
uv run moimi-agent serve --port 8000
```

---

## 4. 제출물 문서 안내
- [`docs/PROPOSAL_10P_DRAFT.md`](docs/PROPOSAL_10P_DRAFT.md) — 제출용 설명서 초안 (문제 정의 · 사용 전후 · 6개 시나리오 실행 결과)
- [`docs/DEMO_VIDEO_SCRIPT.md`](docs/DEMO_VIDEO_SCRIPT.md) — 3분 시연 영상 대본
- [`docs/ARCHITECTURE_AND_SCOPE.md`](docs/ARCHITECTURE_AND_SCOPE.md) — Deep Agents 담당 단계 · 기존 모이미 자산 vs 신규 구현 범위 · 알려진 한계
- [`runs/golden_execution_report.md`](runs/golden_execution_report.md) — 핵심 실행 기록 6건+(행동·침묵·승인거절·개인화 A/B)
