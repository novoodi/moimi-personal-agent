"""Gate 5b: Reflection Constraint & Schedule/Travel Conflict Verification.

Faithful Python port of Moimi existing asset:
  origin/master:app/src/main/java/com/navoodi/morimi/service/ReflectionService.kt

Extended for the Personal Agent Hackathon with:
  - max_travel_minutes deterministic constraint check
  - transport_mode == "car" / parking preference deterministic check
  - fixed_schedules overlap check (including 30-minute travel buffer when locations differ)
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from moimi_agent.gates.schemas import PlaceCandidate, ScheduleDiff, UserProfile


@dataclass(frozen=True)
class ConstraintViolation:
    constraint: str
    matched_in: str


@dataclass(frozen=True)
class ReflectionResult:
    passed: bool
    violations: list[ConstraintViolation] = field(default_factory=list)
    feedback_for_retry: str = ""


class ReflectionService:
    _DISLIKE_PREFIXES = ("싫어요", "싫어함", "싫음", "불호", "비선호")
    _STOPWORDS = frozenset({
        "곳", "것", "데", "거", "등", "좀", "걸", "게", "수", "및", "때", "점", "건",
        "분위기", "스타일", "느낌", "같은", "정도", "쪽", "거는", "그런", "매장", "식당",
    })
    _MIN_TOKEN_LEN = 2

    @classmethod
    def reflect(
        cls,
        places: list[PlaceCandidate],
        activities: list[str],
        user_profile: UserProfile,
        schedule_diff: ScheduleDiff | None = None,
    ) -> ReflectionResult:
        violations: list[ConstraintViolation] = []

        # 1) Precision-first dislike matching on recommended places & activities (never prose summary)
        dislikes = cls._extract_dislikes(user_profile.preferences)
        segments: list[tuple[str, str]] = [
            (f"장소: {p.name}", f"{p.name} {p.category} {p.atmosphere} {p.reason}")
            for p in places
        ] + [("활동", a) for a in activities]

        for dislike in dislikes:
            tokens = cls._content_tokens(dislike)
            if not tokens:
                continue
            for label, text in segments:
                if all(tok in text for tok in tokens):
                    violations.append(ConstraintViolation(constraint=dislike, matched_in=label))
                    break

        # 2) Travel time ceiling check
        for p in places:
            if p.travel_minutes > user_profile.max_travel_minutes:
                violations.append(
                    ConstraintViolation(
                        constraint=f"이동시간 상한 {user_profile.max_travel_minutes}분 초과 ({p.travel_minutes}분)",
                        matched_in=f"장소: {p.name}",
                    )
                )

        # 3) Parking requirement for car users or explicit parking preference
        wants_parking = user_profile.transport_mode == "car" or any(
            "주차" in pref and not any(pref.strip().startswith(x) for x in cls._DISLIKE_PREFIXES)
            for pref in user_profile.preferences
        )
        if wants_parking:
            for p in places:
                if not p.parking_available:
                    violations.append(
                        ConstraintViolation(
                            constraint="자차 이동 / 주차 가능 필수",
                            matched_in=f"장소: {p.name} (주차 불가)",
                        )
                    )

        # 4) Fixed schedule overlap check (with 30-min travel buffer if locations differ)
        if schedule_diff is not None:
            new_start = cls._to_minutes(schedule_diff.new_start)
            new_end = cls._to_minutes(schedule_diff.new_end)
            if new_start is not None and new_end is not None:
                for fixed in user_profile.fixed_schedules:
                    if fixed.date != schedule_diff.new_date:
                        continue
                    f_start = cls._to_minutes(fixed.start_time)
                    f_end = cls._to_minutes(fixed.end_time)
                    if f_start is None or f_end is None:
                        continue
                    buffer_min = 0 if fixed.location in schedule_diff.new_location else 30
                    if new_start < (f_end + buffer_min) and (new_end + buffer_min) > f_start:
                        violations.append(
                            ConstraintViolation(
                                constraint=f"고정 일정 '{fixed.title}'({fixed.start_time}~{fixed.end_time}, {fixed.location}) + 이동버퍼 {buffer_min}분 충돌",
                                matched_in=f"일정 변경안({schedule_diff.new_start}~{schedule_diff.new_end})",
                            )
                        )

        passed = len(violations) == 0
        feedback = ""
        if not passed:
            lines = ["사용자 명시 제약(선호/이동/고정일정) 위반이 감지되었습니다. 아래 사항을 수정해 재추천하세요:"]
            for v in violations:
                lines.append(f"- [{v.matched_in}] 위반: {v.constraint}")
            feedback = "\n".join(lines)

        return ReflectionResult(passed=passed, violations=violations, feedback_for_retry=feedback)

    @classmethod
    def _extract_dislikes(cls, preferences: list[str]) -> list[str]:
        out: list[str] = []
        for raw in preferences:
            entry = raw.strip()
            prefix = next((p for p in cls._DISLIKE_PREFIXES if entry.startswith(p)), None)
            if not prefix:
                continue
            cleaned = entry[len(prefix):].lstrip(": ：").strip()
            if cleaned and cleaned not in out:
                out.append(cleaned)
        return out

    @classmethod
    def _content_tokens(cls, constraint: str) -> list[str]:
        parts = re.split(r"[\s,./·|()\[\]]+", constraint)
        tokens: list[str] = []
        for part in parts:
            t = part.strip()
            if len(t) >= cls._MIN_TOKEN_LEN and t not in cls._STOPWORDS and t not in tokens:
                tokens.append(t)
        return tokens

    @staticmethod
    def _to_minutes(hhmm: str) -> int | None:
        m = re.match(r"^(\d{1,2}):(\d{2})$", hhmm.strip())
        if not m:
            return None
        h, mn = int(m.group(1)), int(m.group(2))
        if not (0 <= h <= 23 and 0 <= mn <= 59):
            return None
        return h * 60 + mn
