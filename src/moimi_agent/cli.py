"""CLI runner for Moimi Proactive Personal Agent (run-all, replay, ab-test, serve)."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.table import Table

from moimi_agent.agent.orchestrator import MoimiProactiveOrchestrator
from moimi_agent.agent.tracer import save_run_json, write_golden_report
from moimi_agent.config import PROJECT_ROOT, load_settings
from moimi_agent.gates.schemas import ScenarioRunResult, UserProfile

SCENARIOS_DIR = PROJECT_ROOT / "data" / "scenarios"


def load_all_scenarios() -> list[dict[str, Any]]:
    items = []
    for p in sorted(SCENARIOS_DIR.glob("*.json")):
        items.append(json.loads(p.read_text(encoding="utf-8")))
    return items


def load_scenario(scenario_id: str) -> dict[str, Any]:
    path = SCENARIOS_DIR / f"{scenario_id}.json"
    if not path.exists():
        raise FileNotFoundError(f"Scenario not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def run_all_golden(llm_mode: str | None = None) -> list[ScenarioRunResult]:
    settings = load_settings()
    orch = MoimiProactiveOrchestrator(settings)
    scenarios = load_all_scenarios()
    results: list[ScenarioRunResult] = []
    is_live = settings.resolved_llm_mode(llm_mode) != "scripted"
    _, high_model = settings.resolved_models(settings.resolved_llm_mode(llm_mode))
    router_model, _ = settings.resolved_models(settings.resolved_llm_mode(llm_mode))

    def _pace_live(calls: int) -> None:
        if is_live and calls > 0:
            orch._quota_exhausted_models.discard(router_model)
            orch._quota_exhausted_models.discard(high_model)
            time.sleep(4.0)

    for sc in scenarios:
        sid = sc["scenario_id"]
        if sid == "s05_hitl_reject_and_relearn":
            initial = orch.run_scenario(sc, llm_mode_override=llm_mode)
            rejected = orch.resume_hitl(
                initial.run_id,
                decision="reject",
                note="시끄러운 이자카야는 싫어요",
            )
            results.append(rejected)
            save_run_json(rejected)
            _pace_live(rejected.llm_call_count)
            # Re-run with learned preference to prove behavioral shift
            updated_profile = UserProfile(**sc["user_profile"]).model_copy(
                update={"preferences": rejected.updated_preferences}
            )
            rerun = orch.run_scenario(sc, llm_mode_override=llm_mode, profile_override=updated_profile)
            rerun_record = rerun.model_copy(
                update={
                    "scenario_id": "s05_hitl_reject_and_relearn_rerun",
                    "scenario_title": f"{sc['title']} [재학습 재실행]",
                }
            )
            results.append(rerun_record)
            save_run_json(rerun_record)
            _pace_live(rerun_record.llm_call_count)
        elif sid == "s06_personalization_ab_diff":
            res_a = orch.run_scenario(sc, llm_mode_override=llm_mode)
            results.append(res_a)
            save_run_json(res_a)
            _pace_live(res_a.llm_call_count)
            prof_b = UserProfile(**sc["profile_b"])
            res_b = orch.run_scenario(sc, llm_mode_override=llm_mode, profile_override=prof_b)
            # Save A as primary scenario record and B alongside
            save_run_json(res_b.model_copy(update={"scenario_id": "s06_personalization_ab_diff_profile_b"}))
            results.append(res_b.model_copy(update={"scenario_id": "s06_personalization_ab_diff_profile_b", "scenario_title": f"{sc['title']} [Profile B]"}))
            _pace_live(res_b.llm_call_count)
        else:
            res = orch.run_scenario(sc, llm_mode_override=llm_mode)
            results.append(res)
            save_run_json(res)
            _pace_live(res.llm_call_count)

    write_golden_report(results)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="moimi-agent", description="Moimi Proactive Personal Agent CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_all = sub.add_parser("run-all", help="6개 골든 시나리오 일괄 재현 및 리포트 생성")
    p_all.add_argument("--llm", choices=["auto", "gemini", "anthropic", "openai", "scripted"], default=None)

    p_rep = sub.add_parser("replay", help="단일 시나리오 재생")
    p_rep.add_argument("scenario_id")
    p_rep.add_argument("--llm", choices=["auto", "gemini", "anthropic", "openai", "scripted"], default=None)
    p_rep.add_argument("--approve", action="store_true")
    p_rep.add_argument("--reject", type=str, default=None)

    p_ab = sub.add_parser("ab-test", help="개인화 A/B 비교 실행 (s06)")
    p_ab.add_argument("--llm", choices=["auto", "gemini", "anthropic", "openai", "scripted"], default=None)

    p_srv = sub.add_parser("serve", help="FastAPI 로컬 데모 콘솔 실행")
    p_srv.add_argument("--host", default="127.0.0.1")
    p_srv.add_argument("--port", type=int, default=8000)

    args = parser.parse_args(argv)
    console = Console()

    if args.command == "run-all":
        results = run_all_golden(llm_mode=args.llm)
        table = Table(title="Moimi Proactive — Golden Scenarios Summary")
        table.add_column("Scenario ID", style="cyan")
        table.add_column("Status", style="bold")
        table.add_column("LLM Calls", justify="right")
        table.add_column("Attempts", justify="right")
        table.add_column("Mutated")
        table.add_column("Top Place / Reason")
        for r in results:
            top = (
                r.prepared_package.recommended_places[0].name
                if r.prepared_package and r.prepared_package.recommended_places
                else (r.gates[-1].reason[:48] if r.gates else "-")
            )
            table.add_row(
                r.scenario_id,
                r.final_status,
                f"{r.llm_call_count} ({r.llm_mode_used})",
                str(r.verification_attempts),
                str(r.external_state_mutated),
                top,
            )
        console.print(table)
        console.print(f"[green]Report saved:[/green] {PROJECT_ROOT / 'runs' / 'golden_execution_report.md'}")
        return 0

    if args.command == "replay":
        sc = load_scenario(args.scenario_id)
        orch = MoimiProactiveOrchestrator()
        res = orch.run_scenario(sc, llm_mode_override=args.llm)
        if res.final_status == "PENDING_APPROVAL":
            if args.approve:
                res = orch.resume_hitl(res.run_id, decision="approve")
            elif args.reject:
                res = orch.resume_hitl(res.run_id, decision="reject", note=args.reject)
        console.print_json(res.model_dump_json(ensure_ascii=False))
        return 0

    if args.command == "ab-test":
        sc = load_scenario("s06_personalization_ab_diff")
        orch = MoimiProactiveOrchestrator()
        res_a = orch.run_scenario(sc, llm_mode_override=args.llm)
        res_b = orch.run_scenario(sc, llm_mode_override=args.llm, profile_override=UserProfile(**sc["profile_b"]))
        console.print("[bold]Profile A:[/bold]", [p.name for p in (res_a.prepared_package.recommended_places if res_a.prepared_package else [])])
        console.print("[bold]Profile B:[/bold]", [p.name for p in (res_b.prepared_package.recommended_places if res_b.prepared_package else [])])
        return 0

    if args.command == "serve":
        import uvicorn
        uvicorn.run("moimi_agent.web.app:app", host=args.host, port=args.port, reload=False)
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
