"""Gate 2a: Origin Recheck & Deterministic PreFilter (0 LLM calls).

Implements Tyri Gate 2/3:
- Re-reads latest room/topic origin state before invoking any LLM; if already CONFIRMED_LOCKED or CANCELLED, stops silently.
- Filters greetings, chatter ("ㅋㅋ", "오케이", "넵"), gratitude, and share-only links/images without calling an LLM.
"""

from __future__ import annotations

import re
from typing import Any

from moimi_agent.gates.schemas import AgentEventInput, GateTrace


class PreFilter:
    # Exact or repeated chatter/acknowledgement patterns
    _CHATTER_EXACT = {
        "ㅇㅋ", "오케이", "ok", "okay", "넵", "네", "네네", "응", "응응", "웅",
        "좋아", "좋아요", "굿", "완전", "진짜", "너무", "완전 좋아", "알겠어", "알겠습니다",
        "확인", "감사", "감사합니다", "고마워", "고마워요", "수고", "수고하셨습니다", "하이", "안녕", "안녕하세요",
    }
    _LAUGH_RE = re.compile(r"^[ㅋㅎㅠㅜ~!?.^\s]+$")
    _URL_ONLY_RE = re.compile(r"^https?://\S+$")
    _ACTIONABLE_KEYWORDS = (
        "취소", "변경", "연기", "수정", "불가", "안돼", "안 돼", "못 가", "못가",
        "폐업", "휴무", "비", "우천", "호우", "태풍", "시험", "야근", "겹쳐",
        "바꿔", "옮겨", "언제", "어디", "몇시", "몇 시", "다시", "다쳤", "아파",
    )

    def evaluate(self, event: AgentEventInput, room_state: dict[str, Any]) -> GateTrace:
        text = event.text.strip()
        lowered = text.lower()

        # 1) Origin recheck (원본 재확인)
        status = str(room_state.get("status", "OPEN")).upper()
        is_reversal = bool(event.metadata.get("is_reversal", False))
        if status in ("CONFIRMED_LOCKED", "CANCELLED") and not is_reversal:
            return GateTrace(
                gate_number=2,
                gate_name="원본 재확인 · 사전 차단 (PreFilter)",
                status="SILENT",
                reason=f"SILENT_RESOLVED: 원본 재확인 결과 이미 '{status}' 상태로 종결된 모임입니다.",
                llm_called=False,
                details={"room_status": status, "is_reversal": is_reversal},
            )

        # 2) Pure share-only media/link without action request
        if event.metadata.get("share_only") is True and not any(k in text for k in self._ACTIONABLE_KEYWORDS):
            return GateTrace(
                gate_number=2,
                gate_name="원본 재확인 · 사전 차단 (PreFilter)",
                status="SILENT",
                reason="SILENT_PREFILTER: 요청 없는 단순 공유/링크로 판단되어 LLM을 호출하지 않습니다.",
                llm_called=False,
                details={"rule": "share_only"},
            )

        # 3) URL-only message
        if self._URL_ONLY_RE.match(text):
            return GateTrace(
                gate_number=2,
                gate_name="원본 재확인 · 사전 차단 (PreFilter)",
                status="SILENT",
                reason="SILENT_PREFILTER: 단순 URL 공유는 개입 대상이 아닙니다.",
                llm_called=False,
                details={"rule": "url_only"},
            )

        # 4) Laughter / punctuation-only / short chatter
        normalized = re.sub(r"[~!?.^\s]+", "", lowered).strip()
        tokens = [re.sub(r"[~!?.]+", "", tok).strip() for tok in lowered.split()]
        tokens = [t for t in tokens if t]
        all_chatter_tokens = bool(tokens) and all(
            (t in self._CHATTER_EXACT or bool(self._LAUGH_RE.match(t))) for t in tokens
        )
        if (
            self._LAUGH_RE.match(text)
            or lowered in self._CHATTER_EXACT
            or (normalized and normalized in self._CHATTER_EXACT and not any(k in text for k in self._ACTIONABLE_KEYWORDS))
            or (all_chatter_tokens and len(text) <= 25 and not any(k in text for k in self._ACTIONABLE_KEYWORDS))
        ):
            return GateTrace(
                gate_number=2,
                gate_name="원본 재확인 · 사전 차단 (PreFilter)",
                status="SILENT",
                reason="SILENT_PREFILTER: 인사·맞장구·단순 반응으로 LLM 호출 없이 침묵 기록합니다.",
                llm_called=False,
                details={"rule": "chatter_or_ack", "sample": text[:40]},
            )

        return GateTrace(
            gate_number=2,
            gate_name="원본 재확인 · 사전 차단 (PreFilter)",
            status="PASS",
            reason="원본 상태 미종결 및 유의미한 판단 후보 통과",
            llm_called=False,
            details={"room_status": status},
        )
