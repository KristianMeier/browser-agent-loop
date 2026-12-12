"""Kommandolinje: følg agenten skridt for skridt i terminalen.

    uv run python -m agent "Find prisen på den billigste røde t-shirt i størrelse M" --testsites --start-url /shop
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from agent.config import AgentConfig
from agent.llm import LLM
from agent.loop import AgentResult, Step
from agent.runner import run_goal


def print_step(step: Step) -> None:
    print(f"\n--- Skridt {step.number} " + "-" * 50)
    print(f"observe  {step.url}  |  {step.title}")
    print(f"think    {step.note or '-'}")
    print(f"act      {step.action_text()}")
    print(f"         -> {step.result}")
    if step.warning:
        print(f"         ADVARSEL: {step.warning}")
    for ev in step.safety_events:
        print(f"         SIKKERHED ({ev['kind']}): {'tilladt' if ev['allowed'] else 'afvist'}, {ev['detail']}")
    sys.stdout.flush()


def print_result(result: AgentResult) -> None:
    print("\n" + "=" * 62)
    if result.status == "done":
        print(f"DONE   {result.answer}")
        print(f"Bevis  \"{result.evidence}\"")
        print(f"Side   {result.final_url}")
    else:
        print(f"FAIL   {result.reason}")
        if result.reason and ("api_key" in result.reason.lower() or "authentication" in result.reason.lower()):
            print("       Tip: kør `ant auth login`, eller sæt miljøvariablen ANTHROPIC_API_KEY.")
    u = result.usage
    print(
        f"\n{len(result.steps)} skridt, {result.seconds:.1f} s, {u.calls} modelkald, "
        f"{u.input_tokens:,} input-tokens ({u.cache_read_tokens:,} fra cache), {u.output_tokens:,} output-tokens"
        + (f", {u.cost * 100:.3f} cent" if u.cost else "")
    )
    if result.trace_dir:
        print(f"Trace: {Path(result.trace_dir) / 'report.html'}")


def ask_user(question: str) -> bool:
    try:
        return input(f"\n{question} [j/N] ").strip().lower() in ("j", "ja", "y", "yes")
    except EOFError:
        return False


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m agent", description="Kør browser-agenten på et mål.")
    p.add_argument("goal", help="Målet i almindelig tekst")
    p.add_argument("--start-url", help="Hvor agenten starter. Med --testsites kan det være en sti, f.eks. /shop")
    p.add_argument("--testsites", action="store_true", help="Start de lokale testsites i baggrunden")
    p.add_argument("--config", type=Path, help="Sti til en TOML-fil (standard: agent.toml, hvis den findes)")
    p.add_argument("--model")
    p.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"])
    p.add_argument("--max-steps", type=int)
    p.add_argument("--max-seconds", type=float)
    p.add_argument("--screenshot", action="store_true", help="Send også et screenshot til modellen i hvert skridt")
    p.add_argument("--headed", action="store_true", help="Vis browservinduet")
    p.add_argument("--no-confirm", action="store_true", help="Afvis automatisk handlinger, der kræver bekræftelse")
    p.add_argument("--runs-dir", help="Hvor traces bliver gemt (standard: runs)")
    return p


def main(argv: list[str] | None = None, llm: LLM | None = None) -> int:
    args = build_parser().parse_args(argv)
    config = AgentConfig.load(
        args.config,
        model=args.model,
        effort=args.effort,
        max_steps=args.max_steps,
        max_seconds=args.max_seconds,
        use_screenshot=True if args.screenshot else None,
        headless=False if args.headed else None,
        runs_dir=args.runs_dir,
    )
    print(f"Mål: {args.goal}")
    print(f"Model: {config.model} (effort {config.effort}), højst {config.max_steps} skridt og {config.max_seconds:.0f} s")
    print(f"Tilladte domæner: {', '.join(config.allowed_domains)}")
    result = run_goal(
        args.goal,
        args.start_url,
        config=config,
        llm=llm,
        confirm=None if args.no_confirm else ask_user,
        on_step=print_step,
        serve_testsites=args.testsites,
    )
    print_result(result)
    return 0 if result.status == "done" else 1
