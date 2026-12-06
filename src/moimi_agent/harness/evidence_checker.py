"""Gate 5c: Server Evidence Checker (Tyri Gate 5 Grounding Verification).

Implements Tyri's "서버 검증 · 근거 확인":
- Checks every Citation in PreparedPackage against valid_sources recorded by the
  ledger and read-only tools.
- Removes hallucinated citations whose source_id or quote lacks backing.
- If no grounded citations remain for an active intervention, converts the outcome
  to SILENT_UNGROUNDED ("원문에 없는 사실은 뺀다 · 남는 게 없으면 침묵").
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from moimi_agent.gates.schemas import Citation, PreparedPackage


@dataclass(frozen=True)
class EvidenceResult:
    passed: bool
    ungrounded_silence: bool
    valid_citations: list[Citation] = field(default_factory=list)
    dropped_citations: list[Citation] = field(default_factory=list)
    reason: str = ""


class EvidenceChecker:
    @classmethod
    def verify(
        cls,
        package: PreparedPackage,
        valid_sources: dict[str, str],
    ) -> EvidenceResult:
        if not package.should_speak:
            return EvidenceResult(
                passed=True,
                ungrounded_silence=False,
                valid_citations=[],
                dropped_citations=[],
                reason="에이전트가 개입 불필요(침묵)로 판단함",
            )

        valid: list[Citation] = []
        dropped: list[Citation] = []

        for cit in package.citations:
            raw_source = valid_sources.get(cit.source_id)
            if not raw_source:
                dropped.append(cit)
                continue
            if cls._quote_matches(cit.quote, raw_source):
                valid.append(cit)
            else:
                dropped.append(cit)

        if not valid:
            return EvidenceResult(
                passed=False,
                ungrounded_silence=True,
                valid_citations=[],
                dropped_citations=dropped,
                reason="SILENT_UNGROUNDED: 원문·도구 조회 결과에서 확인된 근거가 없어 침묵으로 전환합니다.",
            )

        return EvidenceResult(
            passed=True,
            ungrounded_silence=False,
            valid_citations=valid,
            dropped_citations=dropped,
            reason=f"원문 근거 {len(valid)}건 검증 통과" + (f" (미확인 {len(dropped)}건 제거)" if dropped else ""),
        )

    @staticmethod
    def _quote_matches(quote: str, source_text: str) -> bool:
        q = quote.strip()
        if len(q) < 2:
            return False
        if q in source_text:
            return True
        # Token-level fallback for paraphrased/normalized quotes (>=50% meaningful token overlap)
        q_tokens = [t for t in re.split(r"[\s,.:;!?()\[\]]+", q) if len(t) >= 2]
        if not q_tokens:
            return False
        hits = sum(1 for t in q_tokens if t in source_text)
        return (hits / len(q_tokens)) >= 0.5
