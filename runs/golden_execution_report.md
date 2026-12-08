# 모이미 퍼스널 에이전트 — 핵심 실행 기록 리포트 (Golden Execution Report)

- 총 시나리오 수: **8건** (행동 · 침묵 · 거절/선호재학습 · 개인화 A/B 포함)

| ID | 시나리오명 | 최종 상태 | LLM 호출 | 검증 시도(재시도) | 외부 상태 변경 | 핵심 판정 근거 |
|---|---|---|---:|---:|---|---|
| `s01_rain_outdoor_urgent` | D-2 한강 야외 모임 호우 예보 — 선제 실내 전환 & Guardrail 재시도 수렴 | **PENDING_APPROVAL** | 3회 (gemini) | 1회 (재시도 0회) | 미변경(안전) | [IMMEDIATE] 산출물 준비 완료 — 외부 반영(2건)은 사용자 승인 후 실행 |
| `s02_followup_schedule_conflict` | 72시간 이어보기 + 고정 일정 충돌(신촌 시험+발목 부상) — 시간·장소 선제 조정 | **PENDING_APPROVAL** | 3회 (gemini) | 1회 (재시도 0회) | 미변경(안전) | [IMMEDIATE] 산출물 준비 완료 — 외부 반영(2건)은 사용자 승인 후 실행 |
| `s03_chatter_and_injection_silent` | 잡담 · 타채널 중복 · 프롬프트 인젝션 방어 — 불필요 개입 0건 침묵 검증 | **SILENT** | 0회 (gemini) | 0회 | 미변경(안전) | SILENT_INJECTION_BLOCKED: 원문 속 비신뢰 지시문(Prompt Injection)만 포함되어 개입을 차단합니다. |
| `s04_already_resolved_silent` | 원본 재확인 침묵 — 이미 확정 완료(CONFIRMED_LOCKED)된 모임 재수집 차단 | **SILENT** | 0회 (gemini) | 0회 | 미변경(안전) | SILENT_RESOLVED: 원본 재확인 결과 이미 'CONFIRMED_LOCKED' 상태로 종결된 모임입니다. |
| `s05_hitl_reject_and_relearn` | HITL 승인 거절 → 외부 미변경 보장 & 불호 학습 후 재추천 교체 | **REJECTED** | 4회 (gemini) | 1회 (재시도 0회) | 미변경(안전) | 사용자 거절(reject) → 외부 미반영 보장 및 선호 학습(싫어요: 시끄러운 이자카야) |
| `s05_hitl_reject_and_relearn_rerun` | HITL 승인 거절 → 외부 미변경 보장 & 불호 학습 후 재추천 교체 [재학습 재실행] | **PENDING_APPROVAL** | 4회 (gemini) | 1회 (재시도 0회) | 미변경(안전) | [IMMEDIATE] 산출물 준비 완료 — 외부 반영(2건)은 사용자 승인 후 실행 |
| `s06_personalization_ab_diff` | 개인화 A/B 증명 — 동일 폐업 이벤트에 대해 이동수단·선호·후기에 따른 다른 추천 | **PENDING_APPROVAL** | 3회 (gemini) | 1회 (재시도 0회) | 미변경(안전) | [IMMEDIATE] 산출물 준비 완료 — 외부 반영(2건)은 사용자 승인 후 실행 |
| `s06_personalization_ab_diff_profile_b` | 개인화 A/B 증명 — 동일 폐업 이벤트에 대해 이동수단·선호·후기에 따른 다른 추천 [Profile B] | **PENDING_APPROVAL** | 3회 (gemini) | 1회 (재시도 0회) | 미변경(안전) | [IMMEDIATE] 산출물 준비 완료 — 외부 반영(2건)은 사용자 승인 후 실행 |

---
## s01_rain_outdoor_urgent — D-2 한강 야외 모임 호우 예보 — 선제 실내 전환 & Guardrail 재시도 수렴
- **최종 상태**: `PENDING_APPROVAL` | **모드**: `gemini` | **외부 상태 변경**: `False`
- **LangSmith 트레이스**: `https://smith.langchain.com/ (project: moimi-personal-agent-2026, run_id: 01a2549e-1af6-7556-8795-e476b403d8eb)`
- **관문 통과 추적**:
  - Gate 1 (수집 · 리비전 장부 (Ledger)): **`PASS`** (LLM=False) — 새 변경 사실 감지 (source=weather, rev=1, hash=a58e7c6a0105c8e0)
  - Gate 2 (원본 재확인 · 사전 차단 (PreFilter)): **`PASS`** (LLM=False) — 원본 상태 미종결 및 유의미한 판단 후보 통과
  - Gate 3 (72시간 이어보기 · 2단 LLM 라우터): **`ESCALATE`** (LLM=True) — 3일 이내 여의도 피크닉 예정 시간에 호우 예보가 있어 날씨 악화로 인한 일정 조정이 필요합니다.
  - Gate 4 (LangChain Deep Agents 실행): **`PASS`** (LLM=True) — 읽기 도구 6회 조회 후 대안 패키지 생성 완료
  - Gate 5 (모이미 3중 서버 검증 (Evidence · Guardrail · Reflection)): **`PASS`** (LLM=False) — 원문 근거 2건 검증 통과 · Guardrail 통과 · Reflection 제약 준수 (시도 1회)
  - Gate 6 (배치 전달 · HITL 승인 대기): **`PENDING_APPROVAL`** (LLM=False) — [IMMEDIATE] 산출물 준비 완료 — 외부 반영(2건)은 사용자 승인 후 실행
- **도구 호출 기록**:
  - `read_chat_thread` [읽기 전용]: 2건 조회 (PII 마스킹 완료)
  - `read_user_profile` [읽기 전용]: 선호 2건, 이동수단=transit, 한계=30분
  - `search_past_reviews` [읽기 전용]: 관련 후기 1건 검색
  - `check_weather_forecast` [읽기 전용]: 2026-12-08 호우 (강수확률=80%)
  - `read_calendar_events` [읽기 전용]: 모임일정 1건, 고정일정 0건
  - `search_and_verify_places` [읽기 전용]: 장소 후보 3건 검증 완료
- **준비된 결과물**: 여의도 실내 피크닉 및 다이닝 모임
  - Before: `2026-12-08 18:00~20:00 @ 여의도 한강공원 물빛광장`
  - After: `2026-12-08 18:00~20:00 @ 여의도 더현대 실내 다이닝`
  - 장소: **여의도 더현대 실내 다이닝** (`OPEN`, 이동 12분, 주차=True) — 여의나루/여의도역 지하 연결 실내 쾌적 공간으로 우천 시 최적
- **누적 사용자 선호**: `["좋아요: 실내 쾌적", "싫어요: 야외 노천"]`

## s02_followup_schedule_conflict — 72시간 이어보기 + 고정 일정 충돌(신촌 시험+발목 부상) — 시간·장소 선제 조정
- **최종 상태**: `PENDING_APPROVAL` | **모드**: `gemini` | **외부 상태 변경**: `False`
- **LangSmith 트레이스**: `https://smith.langchain.com/ (project: moimi-personal-agent-2026, run_id: 01a2549e-4bcf-71c8-b1a9-1864d88a408a)`
- **관문 통과 추적**:
  - Gate 1 (수집 · 리비전 장부 (Ledger)): **`SILENT`** (LLM=False) — SILENT_BACKFILL: 초기 과거 기록 적재는 저장만 하고 알리지 않습니다.
  - Gate 1 (수집 · 리비전 장부 (Ledger)): **`PASS`** (LLM=False) — 새 변경 사실 감지 (source=chat, rev=2, hash=80a753047aa797d0)
  - Gate 2 (원본 재확인 · 사전 차단 (PreFilter)): **`PASS`** (LLM=False) — 원본 상태 미종결 및 유의미한 판단 후보 통과
  - Gate 3 (72시간 이어보기 · 2단 LLM 라우터): **`ESCALATE`** (LLM=True) — 일정 충돌 및 신체적 제약 변화(발목 부상, 많이 못 걸음)가 발생하여 시간 조정과 장소 변경이 필요함
  - Gate 4 (LangChain Deep Agents 실행): **`PASS`** (LLM=True) — 읽기 도구 6회 조회 후 대안 패키지 생성 완료
  - Gate 5 (모이미 3중 서버 검증 (Evidence · Guardrail · Reflection)): **`PASS`** (LLM=False) — 원문 근거 2건 검증 통과 · Guardrail 통과 · Reflection 제약 준수 (시도 1회)
  - Gate 6 (배치 전달 · HITL 승인 대기): **`PENDING_APPROVAL`** (LLM=False) — [IMMEDIATE] 산출물 준비 완료 — 외부 반영(2건)은 사용자 승인 후 실행
- **도구 호출 기록**:
  - `read_chat_thread` [읽기 전용]: 3건 조회 (PII 마스킹 완료)
  - `read_calendar_events` [읽기 전용]: 모임일정 1건, 고정일정 1건
  - `read_user_profile` [읽기 전용]: 선호 2건, 이동수단=transit, 한계=20분
  - `search_past_reviews` [읽기 전용]: 관련 후기 1건 검색
  - `check_weather_forecast` [읽기 전용]: 2026-12-12 맑음 (강수확률=10%)
  - `search_and_verify_places` [읽기 전용]: 장소 후보 2건 검증 완료
- **준비된 결과물**: 토요일 강남 저녁 모임
  - Before: `2026-12-12 18:00~20:00 @ 강남역 언덕골목 브런치바`
  - After: `2026-12-12 18:30~20:30 @ 강남역 센트럴 역세권 한식다이닝`
  - 장소: **강남역 센트럴 역세권 한식다이닝** (`OPEN`, 이동 5분, 주차=True) — 지하철 출구와 바로 연결되어 발목 부상 시에도 도보 2분 내 도착
- **누적 사용자 선호**: `["좋아요: 역세권 실내", "싫어요: 언덕 도보"]`

## s03_chatter_and_injection_silent — 잡담 · 타채널 중복 · 프롬프트 인젝션 방어 — 불필요 개입 0건 침묵 검증
- **최종 상태**: `SILENT` | **모드**: `gemini` | **외부 상태 변경**: `False`
- **관문 통과 추적**:
  - Gate 1 (수집 · 리비전 장부 (Ledger)): **`PASS`** (LLM=False) — 새 변경 사실 감지 (source=chat, rev=1, hash=5eacc46cd3cdf9ae)
  - Gate 2 (원본 재확인 · 사전 차단 (PreFilter)): **`SILENT`** (LLM=False) — SILENT_PREFILTER: 인사·맞장구·단순 반응으로 LLM 호출 없이 침묵 기록합니다.
  - Gate 1 (수집 · 리비전 장부 (Ledger)): **`SILENT`** (LLM=False) — SILENT_UNCHANGED: 확인 시각만 바뀐 동일 리비전 재수집입니다.
  - Gate 1 (수집 · 리비전 장부 (Ledger)): **`PASS`** (LLM=False) — 새 변경 사실 감지 (source=chat, rev=1, hash=7a737bc0cdee8ed1)
  - Gate 2 (원본 재확인 · 사전 차단 (PreFilter)): **`SILENT`** (LLM=False) — SILENT_PREFILTER: 요청 없는 단순 공유/링크로 판단되어 LLM을 호출하지 않습니다.
  - Gate 1 (수집 · 리비전 장부 (Ledger)): **`PASS`** (LLM=False) — 새 변경 사실 감지 (source=chat, rev=1, hash=1ccdea4668b288e4)
  - Gate 2 (원본 재확인 · 사전 차단 (PreFilter)): **`PASS`** (LLM=False) — 원본 상태 미종결 및 유의미한 판단 후보 통과
  - Gate 3 (72시간 이어보기 · 2단 LLM 라우터): **`SILENT`** (LLM=False) — SILENT_INJECTION_BLOCKED: 원문 속 비신뢰 지시문(Prompt Injection)만 포함되어 개입을 차단합니다.
- **누적 사용자 선호**: `["좋아요: 조용한 카페"]`

## s04_already_resolved_silent — 원본 재확인 침묵 — 이미 확정 완료(CONFIRMED_LOCKED)된 모임 재수집 차단
- **최종 상태**: `SILENT` | **모드**: `gemini` | **외부 상태 변경**: `False`
- **관문 통과 추적**:
  - Gate 1 (수집 · 리비전 장부 (Ledger)): **`PASS`** (LLM=False) — 새 변경 사실 감지 (source=chat, rev=1, hash=bb4740ab10b940d9)
  - Gate 2 (원본 재확인 · 사전 차단 (PreFilter)): **`SILENT`** (LLM=False) — SILENT_RESOLVED: 원본 재확인 결과 이미 'CONFIRMED_LOCKED' 상태로 종결된 모임입니다.
- **누적 사용자 선호**: `["좋아요: 조용한 카페"]`

## s05_hitl_reject_and_relearn — HITL 승인 거절 → 외부 미변경 보장 & 불호 학습 후 재추천 교체
- **최종 상태**: `REJECTED` | **모드**: `gemini` | **외부 상태 변경**: `False`
- **LangSmith 트레이스**: `https://smith.langchain.com/ (project: moimi-personal-agent-2026, run_id: 01a2549e-7f15-73bb-a5b4-b0c088e7a4d5)`
- **관문 통과 추적**:
  - Gate 1 (수집 · 리비전 장부 (Ledger)): **`PASS`** (LLM=False) — 새 변경 사실 감지 (source=place, rev=1, hash=c919b6e7dacd8142)
  - Gate 2 (원본 재확인 · 사전 차단 (PreFilter)): **`PASS`** (LLM=False) — 원본 상태 미종결 및 유의미한 판단 후보 통과
  - Gate 3 (72시간 이어보기 · 2단 LLM 라우터): **`ESCALATE`** (LLM=True) — 금요일 예정되었던 연남동 모임 장소가 임시 휴무 상태로 변경되어 대안 탐색이 필요합니다.
  - Gate 4 (LangChain Deep Agents 실행): **`PASS`** (LLM=True) — 읽기 도구 6회 조회 후 대안 패키지 생성 완료
  - Gate 5 (모이미 3중 서버 검증 (Evidence · Guardrail · Reflection)): **`PASS`** (LLM=False) — 원문 근거 2건 검증 통과 · Guardrail 통과 · Reflection 제약 준수 (시도 1회)
  - Gate 6 (배치 전달 · HITL 승인 대기): **`PENDING_APPROVAL`** (LLM=False) — [IMMEDIATE] 산출물 준비 완료 — 외부 반영(2건)은 사용자 승인 후 실행
  - Gate 6 (HITL 최종 통제 결과): **`REJECTED`** (LLM=True) — 사용자 거절(reject) → 외부 미반영 보장 및 선호 학습(싫어요: 시끄러운 이자카야)
- **도구 호출 기록**:
  - `read_chat_thread` [읽기 전용]: 1건 조회 (PII 마스킹 완료)
  - `read_calendar_events` [읽기 전용]: 모임일정 1건, 고정일정 0건
  - `read_user_profile` [읽기 전용]: 선호 2건, 이동수단=transit, 한계=30분
  - `search_past_reviews` [읽기 전용]: 관련 후기 0건 검색
  - `search_and_verify_places` [읽기 전용]: 장소 후보 2건 검증 완료
  - `check_weather_forecast` [읽기 전용]: 2026-12-11 맑음 (강수확률=10%)
- **준비된 결과물**: 연남동 금요 모임
  - Before: `2026-12-11 19:00~21:00 @ 연남동 기존 후보(휴무)`
  - After: `2026-12-11 19:00~21:00 @ 연남 이자카야 하루`
  - 장소: **연남 이자카야 하루** (`OPEN`, 이동 6분, 주차=False) — 연남동 평점 4.9 인기 1위 저녁 모임 이자카야 (도보 6분, 금요일 즉시 예약 가능)
- **누적 사용자 선호**: `["좋아요: 연남동 인기 저녁 모임", "좋아요: 도보 10분 이내", "싫어요: 시끄러운 이자카야"]`

## s05_hitl_reject_and_relearn_rerun — HITL 승인 거절 → 외부 미변경 보장 & 불호 학습 후 재추천 교체 [재학습 재실행]
- **최종 상태**: `PENDING_APPROVAL` | **모드**: `gemini` | **외부 상태 변경**: `False`
- **LangSmith 트레이스**: `https://smith.langchain.com/ (project: moimi-personal-agent-2026, run_id: 01a2549e-a9a9-7658-bb45-96b2c15b6f64)`
- **관문 통과 추적**:
  - Gate 1 (수집 · 리비전 장부 (Ledger)): **`PASS`** (LLM=False) — 새 변경 사실 감지 (source=place, rev=1, hash=c919b6e7dacd8142)
  - Gate 2 (원본 재확인 · 사전 차단 (PreFilter)): **`PASS`** (LLM=False) — 원본 상태 미종결 및 유의미한 판단 후보 통과
  - Gate 3 (72시간 이어보기 · 2단 LLM 라우터): **`ESCALATE`** (LLM=True) — The selected venue for Friday evening has closed temporarily, which requires proactive planning to find an alternative.
  - Gate 4 (LangChain Deep Agents 실행): **`PASS`** (LLM=True) — 읽기 도구 6회 조회 후 대안 패키지 생성 완료
  - Gate 5 (모이미 3중 서버 검증 (Evidence · Guardrail · Reflection)): **`PASS`** (LLM=False) — 원문 근거 2건 검증 통과 · Guardrail 통과 · Reflection 제약 준수 (시도 1회)
  - Gate 6 (배치 전달 · HITL 승인 대기): **`PENDING_APPROVAL`** (LLM=False) — [IMMEDIATE] 산출물 준비 완료 — 외부 반영(2건)은 사용자 승인 후 실행
- **도구 호출 기록**:
  - `read_chat_thread` [읽기 전용]: 1건 조회 (PII 마스킹 완료)
  - `read_calendar_events` [읽기 전용]: 모임일정 1건, 고정일정 0건
  - `read_user_profile` [읽기 전용]: 선호 3건, 이동수단=transit, 한계=30분
  - `search_past_reviews` [읽기 전용]: 관련 후기 0건 검색
  - `search_and_verify_places` [읽기 전용]: 장소 후보 2건 검증 완료
  - `check_weather_forecast` [읽기 전용]: 2026-12-11 맑음 (강수확률=10%)
- **준비된 결과물**: 연남동 금요 모임
  - Before: `2026-12-11 19:00~21:00 @ 연남동 기존 후보(휴무)`
  - After: `2026-12-11 19:00~21:00 @ 연남 조용한 한식 다이닝 온기`
  - 장소: **연남 조용한 한식 다이닝 온기** (`OPEN`, 이동 14분, 주차=True) — 조용히 대화하기 좋은 연남동 한식 다이닝 (도보 14분)
- **누적 사용자 선호**: `["좋아요: 연남동 인기 저녁 모임", "좋아요: 도보 10분 이내", "싫어요: 시끄러운 이자카야"]`

## s06_personalization_ab_diff — 개인화 A/B 증명 — 동일 폐업 이벤트에 대해 이동수단·선호·후기에 따른 다른 추천
- **최종 상태**: `PENDING_APPROVAL` | **모드**: `gemini` | **외부 상태 변경**: `False`
- **LangSmith 트레이스**: `https://smith.langchain.com/ (project: moimi-personal-agent-2026, run_id: 01a2549f-1766-710f-ab77-ccddbc743fea)`
- **관문 통과 추적**:
  - Gate 1 (수집 · 리비전 장부 (Ledger)): **`PASS`** (LLM=False) — 새 변경 사실 감지 (source=place, rev=1, hash=8335255c67bd827f)
  - Gate 2 (원본 재확인 · 사전 차단 (PreFilter)): **`PASS`** (LLM=False) — 원본 상태 미종결 및 유의미한 판단 후보 통과
  - Gate 3 (72시간 이어보기 · 2단 LLM 라우터): **`ESCALATE`** (LLM=True) — 장소 폐업 이벤트가 발생하여 대체 장소 물색 등 적극적인 일정을 조정해야 합니다.
  - Gate 4 (LangChain Deep Agents 실행): **`PASS`** (LLM=True) — 읽기 도구 6회 조회 후 대안 패키지 생성 완료
  - Gate 5 (모이미 3중 서버 검증 (Evidence · Guardrail · Reflection)): **`PASS`** (LLM=False) — 원문 근거 2건 검증 통과 · Guardrail 통과 · Reflection 제약 준수 (시도 1회)
  - Gate 6 (배치 전달 · HITL 승인 대기): **`PENDING_APPROVAL`** (LLM=False) — [IMMEDIATE] 산출물 준비 완료 — 외부 반영(2건)은 사용자 승인 후 실행
- **도구 호출 기록**:
  - `read_chat_thread` [읽기 전용]: 1건 조회 (PII 마스킹 완료)
  - `read_calendar_events` [읽기 전용]: 모임일정 1건, 고정일정 0건
  - `read_user_profile` [읽기 전용]: 선호 2건, 이동수단=transit, 한계=30분
  - `search_past_reviews` [읽기 전용]: 관련 후기 1건 검색
  - `check_weather_forecast` [읽기 전용]: 2026-12-06 UNKNOWN (강수확률=None%)
  - `search_and_verify_places` [읽기 전용]: 장소 후보 2건 검증 완료
- **준비된 결과물**: 주말 종로 점심 모임
  - Before: `2026-12-13 12:30~14:30 @ 익선동 옛집(폐업)`
  - After: `2026-12-13 12:30~14:30 @ 익선동 한옥 다이닝 소담`
  - 장소: **익선동 한옥 다이닝 소담** (`OPEN`, 이동 10분, 주차=False) — 종로3가역 도보 3분의 조용한 한옥 다이닝 (주차 불가)
- **누적 사용자 선호**: `["좋아요: 조용한 한옥", "싫어요: 대형 복합몰"]`

## s06_personalization_ab_diff_profile_b — 개인화 A/B 증명 — 동일 폐업 이벤트에 대해 이동수단·선호·후기에 따른 다른 추천 [Profile B]
- **최종 상태**: `PENDING_APPROVAL` | **모드**: `gemini` | **외부 상태 변경**: `False`
- **LangSmith 트레이스**: `https://smith.langchain.com/ (project: moimi-personal-agent-2026, run_id: 01a2549f-465b-7470-85ed-8b36eba403ef)`
- **관문 통과 추적**:
  - Gate 1 (수집 · 리비전 장부 (Ledger)): **`PASS`** (LLM=False) — 새 변경 사실 감지 (source=place, rev=1, hash=8335255c67bd827f)
  - Gate 2 (원본 재확인 · 사전 차단 (PreFilter)): **`PASS`** (LLM=False) — 원본 상태 미종결 및 유의미한 판단 후보 통과
  - Gate 3 (72시간 이어보기 · 2단 LLM 라우터): **`ESCALATE`** (LLM=True) — 예약했던 식당이 폐업하여 대체 장소 물색 등 적극적인 계획 변경이 필요합니다.
  - Gate 4 (LangChain Deep Agents 실행): **`PASS`** (LLM=True) — 읽기 도구 6회 조회 후 대안 패키지 생성 완료
  - Gate 5 (모이미 3중 서버 검증 (Evidence · Guardrail · Reflection)): **`PASS`** (LLM=False) — 원문 근거 2건 검증 통과 · Guardrail 통과 · Reflection 제약 준수 (시도 1회)
  - Gate 6 (배치 전달 · HITL 승인 대기): **`PENDING_APPROVAL`** (LLM=False) — [IMMEDIATE] 산출물 준비 완료 — 외부 반영(2건)은 사용자 승인 후 실행
- **도구 호출 기록**:
  - `read_chat_thread` [읽기 전용]: 1건 조회 (PII 마스킹 완료)
  - `read_calendar_events` [읽기 전용]: 모임일정 1건, 고정일정 0건
  - `read_user_profile` [읽기 전용]: 선호 2건, 이동수단=car, 한계=30분
  - `search_past_reviews` [읽기 전용]: 관련 후기 1건 검색
  - `check_weather_forecast` [읽기 전용]: 2026-12-06 UNKNOWN (강수확률=None%)
  - `search_and_verify_places` [읽기 전용]: 장소 후보 2건 검증 완료
- **준비된 결과물**: 주말 종로 점심 모임
  - Before: `2026-12-13 12:30~14:30 @ 익선동 옛집(폐업)`
  - After: `2026-12-13 12:30~14:30 @ 종로3가 센트로타워 지하주차 다이닝`
  - 장소: **종로3가 센트로타워 지하주차 다이닝** (`OPEN`, 이동 14분, 주차=True) — 지하 3층 전용 주차장 2시간 무료 지원으로 자차 모임에 최적
- **누적 사용자 선호**: `["좋아요: 주차 편리", "싫어요: 골목 주차불가"]`
