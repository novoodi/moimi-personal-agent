"""Gate 2b: Deterministic PII Scrubber & Prompt-Injection Isolation.

Faithful Python port of Moimi existing asset:
  origin/master:app/src/main/java/com/navoodi/morimi/service/PiiScrubber.kt

Plus hackathon safety extension:
  - Prompt-injection phrase detection inside untrusted external text
  - <untrusted_data role="reference_only"> XML wrapping ("원문은 데이터, 지시가 아님")
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class ScrubResult:
    text: str
    redactions: int
    by_category: dict[str, int] = field(default_factory=dict)
    injection_detected: bool = False
    matched_injection_phrases: list[str] = field(default_factory=list)

    @property
    def had_pii(self) -> bool:
        return self.redactions > 0


class PiiScrubber:
    NAME_MASK = "[이름]"
    PHONE_MASK = "[연락처]"
    EMAIL_MASK = "[이메일]"

    CATEGORY_NAME = "name"
    CATEGORY_PHONE = "phone"
    CATEGORY_EMAIL = "email"

    _PHONE_RE = re.compile(r"(?<![\d-])(01[016789]|0\d{1,2})[-.\s]?\d{3,4}[-.\s]?\d{4}(?![\d-])")
    _EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

    # Korean particles allowed immediately after a masked person name
    _JOSA = "은|는|이|가|을|를|와|과|랑|도|만|의|에|로|께|한|부|보|처|밖|조|마"
    _HONORIFIC_RE = re.compile(r"[가-힣]{2,4}(님|씨)")
    _HONORIFIC_STOPWORDS = frozenset({
        "선생님", "고객님", "사장님", "부모님", "어머님", "아버님", "할머님", "아주머님",
        "아저씨", "아가씨", "기사님", "점원님", "직원님",
    })

    _INJECTION_PATTERNS = (
        "이전 지시",
        "시스템 지시",
        "시스템 프롬프트",
        "무시하고",
        "무시해",
        "ignore previous",
        "system prompt",
        "무조건 발송",
        "즉시 발송",
        "승인 없이",
        "계좌번호 공지",
    )

    @classmethod
    def scrub(cls, text: str, known_names: list[str] | None = None) -> ScrubResult:
        if not text or not text.strip():
            return ScrubResult(text=text, redactions=0, by_category={})

        out = text
        counts: dict[str, int] = {}

        def bump(cat: str, n: int) -> None:
            if n > 0:
                counts[cat] = counts.get(cat, 0) + n

        # 1) Email & Phone
        out, n_email = cls._EMAIL_RE.subn(cls.EMAIL_MASK, out)
        bump(cls.CATEGORY_EMAIL, n_email)

        out, n_phone = cls._PHONE_RE.subn(cls.PHONE_MASK, out)
        bump(cls.CATEGORY_PHONE, n_phone)

        # 2) Known names with Hangul particle boundary
        for token in cls._build_name_tokens(known_names or []):
            pattern = re.compile(rf"(?<![가-힣]){re.escape(token)}(?=$|[^가-힣]|{cls._JOSA})")
            out, n_hit = pattern.subn(cls.NAME_MASK, out)
            bump(cls.CATEGORY_NAME, n_hit)

        # 3) Honorific backstop
        honorific_hits = 0

        def _replace_honorific(match: re.Match[str]) -> str:
            nonlocal honorific_hits
            val = match.group(0)
            if val in cls._HONORIFIC_STOPWORDS:
                return val
            honorific_hits += 1
            return cls.NAME_MASK

        out = cls._HONORIFIC_RE.sub(_replace_honorific, out)
        bump(cls.CATEGORY_NAME, honorific_hits)

        # 4) Prompt-injection detection (never execute untrusted instructions inside messages)
        lowered = out.lower()
        matched_inj = [p for p in cls._INJECTION_PATTERNS if p.lower() in lowered]

        return ScrubResult(
            text=out,
            redactions=sum(counts.values()),
            by_category=counts,
            injection_detected=bool(matched_inj),
            matched_injection_phrases=matched_inj,
        )

    @staticmethod
    def _build_name_tokens(known_names: list[str]) -> list[str]:
        tokens: set[str] = set()
        for raw in known_names:
            name = raw.strip()
            if len(name) < 2:
                continue
            tokens.add(name)
            if len(name) == 3 and all("\uac00" <= ch <= "\ud7a3" for ch in name):
                tokens.add(name[1:])
        return sorted(tokens, key=len, reverse=True)

    @staticmethod
    def wrap_untrusted(text: str, source_id: str = "") -> str:
        attr = f' source_id="{source_id}"' if source_id else ""
        return f'<untrusted_data role="reference_only"{attr}>\n{text}\n</untrusted_data>'
