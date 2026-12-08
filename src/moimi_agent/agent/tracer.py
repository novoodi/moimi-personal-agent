"""Tracing, LangSmith wiring, and golden JSON/Markdown report persistence."""

from __future__ import annotations

import json
import os
from pathlib import Path

from moimi_agent.config import PROJECT_ROOT, Settings
from moimi_agent.gates.schemas import ScenarioRunResult


def configure_langsmith(settings: Settings) -> bool:
    """Enable LangSmith tracing cleanly only when a real API key is provided."""
    if settings.langsmith_tracing and settings.langsmith_api_key:
        os.environ["LANGSMITH_TRACING"] = "true"
        os.environ["LANGCHAIN_TRACING_V2"] = "true"
        os.environ["LANGSMITH_API_KEY"] = settings.langsmith_api_key
        os.environ["LANGCHAIN_API_KEY"] = settings.langsmith_api_key
        os.environ["LANGSMITH_PROJECT"] = settings.langsmith_project
        os.environ["LANGCHAIN_PROJECT"] = settings.langsmith_project
        return True
    os.environ["LANGSMITH_TRACING"] = "false"
    os.environ["LANGCHAIN_TRACING_V2"] = "false"
    return False


def save_run_json(result: ScenarioRunResult, out_dir: Path | None = None) -> Path:
    target_dir = out_dir or (PROJECT_ROOT / "runs" / "golden")
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{result.scenario_id}.json"
    path.write_text(result.model_dump_json(indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def write_golden_report(results: list[ScenarioRunResult], out_path: Path | None = None) -> Path:
    path = out_path or (PROJECT_ROOT / "runs" / "golden_execution_report.md")
    path.parent.mkdir(parents=True, exist_ok=True)

    lines = [
        "# 모이미 퍼스널 에이전트 — 핵심 실행 기록 리포트 (Golden Execution Report)",
        "",
        f"- 총 시나리오 수: **{len(results)}건** (행동 · 침묵 · 거절/선호재학습 · 개인화 A/B 포함)",
        "",
        "| ID | 시나리오명 | 최종 상태 | LLM 호출 | 검증 시도(재시도) | 외부 상태 변경 | 핵심 판정 근거 |",
        "|---|---|---|---:|---:|---|---|",
    ]
    for r in results:
        last_reason = r.gates[-1].reason if r.gates else "-"
        attempts_label = (
            f"{r.verification_attempts}회 (재시도 {max(0, r.verification_attempts - 1)}회)"
            if r.verification_attempts > 0
            else "0회"
        )
        lines.append(
            f"| `{r.scenario_id}` | {r.scenario_title} | **{r.final_status}** | "
            f"{r.llm_call_count}회 ({r.llm_mode_used}) | {attempts_label} | "
            f"{'변경됨' if r.external_state_mutated else '미변경(안전)'} | {last_reason} |"
        )

    lines.append("")
    lines.append("---")
    for r in results:
        lines.append(f"## {r.scenario_id} — {r.scenario_title}")
        lines.append(f"- **최종 상태**: `{r.final_status}` | **모드**: `{r.llm_mode_used}` | **외부 상태 변경**: `{r.external_state_mutated}`")
        if r.langsmith_run_url:
            lines.append(f"- **LangSmith 트레이스**: `{r.langsmith_run_url}`")
        lines.append("- **관문 통과 추적**:")
        for g in r.gates:
            lines.append(f"  - Gate {g.gate_number} ({g.gate_name}): **`{g.status}`** (LLM={g.llm_called}) — {g.reason}")
        if r.tool_calls:
            lines.append("- **도구 호출 기록**:")
            for tc in r.tool_calls:
                ro = "읽기 전용" if tc.read_only else "승인 필수 실행"
                lines.append(f"  - `{tc.tool_name}` [{ro}]: {tc.result_summary}")
        if r.prepared_package and r.prepared_package.should_speak:
            pkg = r.prepared_package
            lines.append(f"- **준비된 결과물**: {pkg.headline}")
            if pkg.schedule_diff:
                lines.append(f"  - Before: `{pkg.schedule_diff.before_summary}`")
                lines.append(f"  - After: `{pkg.schedule_diff.after_summary}`")
            for p in pkg.recommended_places:
                lines.append(f"  - 장소: **{p.name}** (`{p.status}`, 이동 {p.travel_minutes}분, 주차={p.parking_available}) — {p.reason}")
        if r.updated_preferences:
            lines.append(f"- **누적 사용자 선호**: `{json.dumps(r.updated_preferences, ensure_ascii=False)}`")
        lines.append("")

    path.write_text("\n".join(lines), encoding="utf-8")
    return path
