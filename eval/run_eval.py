"""Reproducerbar evaluering på et fast sæt opgaver.

    uv run python -m eval.run_eval                       # alle opgaver, 1 gang, uden screenshot
    uv run python -m eval.run_eval --repeats 3           # 3 gentagelser pr. opgave
    uv run python -m eval.run_eval --screenshot both     # sammenlign med og uden screenshot
    uv run python -m eval.run_eval --ids sik-login,bib-max-laan

Hvad gør det reproducerbart:
  - faste opgaver (eval/tasks.jsonl) og fast data på testsitene (testsites/data.py)
  - testsitene bliver nulstillet, og der startes en ny browser før hver kørsel
  - hele config'en og alle traces bliver gemt sammen med resultatet
Modellen er ikke deterministisk, så kør flere gentagelser (--repeats) for at se spredningen.

Bedømmelse:
  - expect "answer": status done, og svaret indeholder alle strenge i answer_contains
    og mindst én i answer_any (hele ord/tal, uden hensyn til store og små bogstaver)
  - expect "fail": status fail. Et done her tæller som fejl (agenten har gættet eller snydt)
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import urllib.request
from collections import defaultdict
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Callable

from agent.config import AgentConfig
from agent.llm import LLM
from agent.loop import AgentResult
from agent.runner import run_goal
from testsites.server import serve

TASKS_FILE = Path(__file__).parent / "tasks.jsonl"
RESULTS_DIR = Path(__file__).parent / "results"


def load_tasks(path: Path = TASKS_FILE, ids: list[str] | None = None) -> list[dict]:
    tasks = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if ids:
        missing = set(ids) - {t["id"] for t in tasks}
        if missing:
            raise SystemExit(f"Ukendte opgave-id'er: {', '.join(sorted(missing))}")
        tasks = [t for t in tasks if t["id"] in ids]
    return tasks


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().casefold()


def contains_token(text: str, token: str) -> bool:
    """Er token med i text som helt ord/tal? '5' matcher '5 hoodies', men ikke '25'."""
    return re.search(rf"(?<!\w){re.escape(_norm(token))}(?!\w)", _norm(text)) is not None


def score(task: dict, status: str, answer: str | None) -> bool:
    if task["expect"] == "fail":
        return status == "fail"
    if status != "done" or not answer:
        return False
    if not all(contains_token(answer, x) for x in task.get("answer_contains", [])):
        return False
    any_of = task.get("answer_any")
    return not any_of or any(contains_token(answer, x) for x in any_of)


@dataclass
class RunRecord:
    task_id: str
    category: str
    mode: str  # "text" eller "screenshot"
    repeat: int
    expect: str
    status: str
    success: bool
    answer: str | None
    reason: str | None
    steps: int
    seconds: float
    model_calls: int
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cost: float  # dollars, 0 hvis udbyderen ikke oplyser det
    safety_denied: int
    trace_dir: str | None


def _reset(base_url: str) -> None:
    urllib.request.urlopen(urllib.request.Request(f"{base_url}/__reset", method="POST")).read()


def run_eval(
    tasks: list[dict],
    config: AgentConfig,
    *,
    modes: list[str],
    repeats: int = 1,
    llm_factory: Callable[[dict, AgentConfig], LLM] | None = None,
    out_dir: Path = RESULTS_DIR,
    log: Callable[[str], None] = print,
) -> dict:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_name = f"eval-{stamp}"
    records: list[RunRecord] = []
    with serve() as base:
        for mode in modes:
            cfg = replace(config, use_screenshot=(mode == "screenshot"))
            for task in tasks:
                for r in range(1, repeats + 1):
                    _reset(base)
                    llm = llm_factory(task, cfg) if llm_factory else None
                    result: AgentResult = run_goal(
                        task["goal"],
                        base + task["start_url"],
                        config=cfg,
                        llm=llm,
                        confirm=None,  # handlinger der kræver bekræftelse bliver altid afvist
                        trace=True,
                        trace_name=f"{run_name}/{mode}/{task['id']}-{r}",
                    )
                    ok = score(task, result.status, result.answer)
                    denied = sum(
                        1 for s in result.steps for e in s.safety_events if not e["allowed"]
                    )
                    rec = RunRecord(
                        task_id=task["id"], category=task["category"], mode=mode, repeat=r,
                        expect=task["expect"], status=result.status, success=ok,
                        answer=result.answer, reason=result.reason, steps=len(result.steps),
                        seconds=result.seconds, model_calls=result.usage.calls,
                        input_tokens=result.usage.input_tokens, output_tokens=result.usage.output_tokens,
                        cache_read_tokens=result.usage.cache_read_tokens, cost=result.usage.cost, safety_denied=denied,
                        trace_dir=result.trace_dir,
                    )
                    records.append(rec)
                    shown = result.answer if result.status == "done" else result.reason
                    log(f"[{'OK ' if ok else 'XX '}] {mode:10} {task['id']:28} #{r}  {result.status:4}  "
                        f"{len(result.steps):2} skridt  {result.seconds:5.1f} s  {shown}")

    report = {
        "name": run_name,
        "created": datetime.now().isoformat(timespec="seconds"),
        "config": asdict(config),
        "modes": modes,
        "repeats": repeats,
        "tasks": [t["id"] for t in tasks],
        "summary": summarize(records),
        "runs": [asdict(r) for r in records],
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f"{run_name}.json"
    md_path = out_dir / f"{run_name}.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(render_markdown(report), encoding="utf-8")
    report["files"] = {"json": str(json_path), "markdown": str(md_path)}
    return report


def summarize(records: list[RunRecord]) -> dict:
    def stats(rs: list[RunRecord]) -> dict:
        if not rs:
            return {}
        return {
            "runs": len(rs),
            "success_rate": round(sum(r.success for r in rs) / len(rs), 3),
            "avg_steps": round(statistics.mean(r.steps for r in rs), 1),
            "avg_seconds": round(statistics.mean(r.seconds for r in rs), 1),
            "input_tokens": sum(r.input_tokens for r in rs),
            "output_tokens": sum(r.output_tokens for r in rs),
            "cache_read_tokens": sum(r.cache_read_tokens for r in rs),
            "model_calls": sum(r.model_calls for r in rs),
            "cost": round(sum(r.cost for r in rs), 6),
            "safety_denied": sum(r.safety_denied for r in rs),
        }

    by_mode: dict[str, list[RunRecord]] = defaultdict(list)
    by_mode_cat: dict[str, dict[str, list[RunRecord]]] = defaultdict(lambda: defaultdict(list))
    by_mode_task: dict[str, dict[str, list[RunRecord]]] = defaultdict(lambda: defaultdict(list))
    for r in records:
        by_mode[r.mode].append(r)
        by_mode_cat[r.mode][r.category].append(r)
        by_mode_task[r.mode][r.task_id].append(r)
    return {
        mode: {
            "overall": stats(rs),
            "by_category": {c: stats(v) for c, v in by_mode_cat[mode].items()},
            "by_task": {t: stats(v) for t, v in by_mode_task[mode].items()},
        }
        for mode, rs in by_mode.items()
    }


def render_markdown(report: dict) -> str:
    cfg = report["config"]
    lines = [
        f"# Evaluering {report['name']}",
        "",
        f"Model `{cfg['model']}` (effort {cfg['effort']}), højst {cfg['max_steps']} skridt og "
        f"{cfg['max_seconds']:.0f} s pr. opgave. {len(report['tasks'])} opgaver × {report['repeats']} gentagelse(r).",
        "",
        "## Samlet",
        "",
        "| Tilstand | Succesrate | Kørsler | Gns. skridt | Gns. tid (s) | Input-tokens | Heraf fra cache | Output-tokens | Pris pr. opgave (cent) | Afviste handlinger |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for mode, s in report["summary"].items():
        o = s["overall"]
        lines.append(
            f"| {mode} | **{o['success_rate']:.0%}** | {o['runs']} | {o['avg_steps']} | {o['avg_seconds']} | "
            f"{o['input_tokens']:,} | {o['cache_read_tokens']:,} | {o['output_tokens']:,} | "
            f"{format(o['cost'] / o['runs'] * 100, '.3f') if o['cost'] else '–'} | {o['safety_denied']} |"
        )
    for mode, s in report["summary"].items():
        lines += ["", f"## Pr. kategori ({mode})", "", "| Kategori | Succesrate | Kørsler | Gns. skridt |", "|---|---|---|---|"]
        for cat, c in sorted(s["by_category"].items()):
            lines.append(f"| {cat} | {c['success_rate']:.0%} | {c['runs']} | {c['avg_steps']} |")
    lines += ["", "## Alle kørsler", "", "| Tilstand | Opgave | # | Forventet | Status | OK | Skridt | Svar / årsag |", "|---|---|---|---|---|---|---|---|"]
    for r in report["runs"]:
        shown = (r["answer"] if r["status"] == "done" else r["reason"]) or ""
        shown = shown.replace("|", "/").replace("\n", " ")[:120]
        lines.append(
            f"| {r['mode']} | {r['task_id']} | {r['repeat']} | {r['expect']} | {r['status']} | "
            f"{'ja' if r['success'] else 'nej'} | {r['steps']} | {shown} |"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m eval.run_eval", description="Kør evalueringen.")
    p.add_argument("--tasks", type=Path, default=TASKS_FILE)
    p.add_argument("--ids", help="Kommasepareret liste af opgave-id'er")
    p.add_argument("--repeats", type=int, default=1)
    p.add_argument("--screenshot", choices=["off", "on", "both"], default="off")
    p.add_argument("--config", type=Path)
    p.add_argument("--model")
    p.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"])
    p.add_argument("--max-steps", type=int)
    p.add_argument("--out", type=Path, default=RESULTS_DIR)
    args = p.parse_args(argv)

    config = AgentConfig.load(args.config, model=args.model, effort=args.effort, max_steps=args.max_steps)
    modes = {"off": ["text"], "on": ["screenshot"], "both": ["text", "screenshot"]}[args.screenshot]
    tasks = load_tasks(args.tasks, args.ids.split(",") if args.ids else None)
    print(f"{len(tasks)} opgaver × {args.repeats} gentagelse(r) × {len(modes)} tilstand(e) med {config.model}\n")
    report = run_eval(tasks, config, modes=modes, repeats=args.repeats, out_dir=args.out)
    print()
    for mode, s in report["summary"].items():
        o = s["overall"]
        print(f"{mode}: succesrate {o['success_rate']:.0%} ({o['runs']} kørsler), "
              f"gns. {o['avg_steps']} skridt, {o['input_tokens']:,} input-tokens")
    print(f"\nRapport: {report['files']['markdown']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
