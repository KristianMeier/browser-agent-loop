"""Logning af hvert skridt med screenshot.

Hver kørsel får sin egen mappe under runs/:

    runs/20261206-141502-find-prisen-paa-den-billigste/
      meta.json        mål og config
      trace.jsonl      én linje pr. skridt (observation, note, handling, resultat, tokens, sikkerhed)
      step-01.png ...  screenshot før hvert skridt
      final.png        screenshot af siden med beviset
      result.json      slutresultat
      report.html      alt ovenstående som én side, man kan åbne i en browser
"""

from __future__ import annotations

import html
import json
import re
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from agent.browser import BrowserSession
    from agent.config import AgentConfig
    from agent.loop import AgentResult, Step


class NullTracer:
    """Tracer der ikke gemmer noget."""

    run_dir: str | None = None

    def start(self, goal: str, config: "AgentConfig") -> None:
        pass

    def screenshot(self, browser: "BrowserSession", name: str) -> str | None:
        return None

    def record(self, step: "Step") -> None:
        pass

    def finish(self, result: "AgentResult") -> None:
        pass


def slugify(text: str, max_len: int = 40) -> str:
    text = text.lower().replace("æ", "ae").replace("ø", "oe").replace("å", "aa")
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:max_len].rstrip("-") or "run"


class Tracer(NullTracer):
    def __init__(self, runs_dir: str | Path = "runs", name: str | None = None):
        self.runs_dir = Path(runs_dir)
        self.name = name
        self.run_dir = None
        self.goal = ""
        self.steps: list[dict] = []

    def start(self, goal: str, config: "AgentConfig") -> None:
        self.goal = goal
        self.steps = []
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")[:-3]
        d = self.runs_dir / (self.name or f"{stamp}-{slugify(goal)}")
        d.mkdir(parents=True, exist_ok=True)
        self.run_dir = str(d)
        meta = {"goal": goal, "started": datetime.now().isoformat(timespec="seconds"), "config": asdict(config)}
        (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        (d / "trace.jsonl").write_text("", encoding="utf-8")

    def screenshot(self, browser: "BrowserSession", name: str) -> str | None:
        if not self.run_dir:
            return None
        path = Path(self.run_dir) / f"{name}.png"
        try:
            browser.screenshot(str(path))
        except Exception:
            return None
        return str(path)

    def record(self, step: "Step") -> None:
        if not self.run_dir:
            return
        d = step.to_dict()
        self.steps.append(d)
        with open(Path(self.run_dir) / "trace.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")

    def finish(self, result: "AgentResult") -> None:
        if not self.run_dir:
            return
        d = Path(self.run_dir)
        (d / "result.json").write_text(json.dumps(result.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        (d / "report.html").write_text(render_report(result, self.steps), encoding="utf-8")


# --- HTML-rapport ---------------------------------------------------------------

def _e(x: object) -> str:
    return html.escape(str(x))


def _img(path: str | None) -> str:
    if not path:
        return ""
    name = Path(path).name
    return f'<a href="{_e(name)}"><img src="{_e(name)}" loading="lazy"></a>'


def render_report(result: "AgentResult", steps: list[dict]) -> str:
    ok = result.status == "done"
    u = result.usage
    summary = [
        f'<p class="status {"ok" if ok else "fail"}">{"DONE" if ok else "FAIL"}</p>',
        f"<p><b>Mål:</b> {_e(result.goal)}</p>",
    ]
    if ok:
        summary.append(f"<p><b>Svar:</b> {_e(result.answer)}</p><p><b>Bevis:</b> “{_e(result.evidence)}”</p>")
    else:
        summary.append(f"<p><b>Årsag:</b> {_e(result.reason)}</p>")
    summary.append(
        f"<p class=meta>{len(steps)} skridt · {result.seconds:.1f} s · {u.calls} modelkald · "
        f"{u.input_tokens:,} input-tokens ({u.cache_read_tokens:,} fra cache) · {u.output_tokens:,} output-tokens · "
        f"slut-URL: {_e(result.final_url)}</p>"
    )
    rows = []
    for s in steps:
        args = ", ".join(f"{k}={v!r}" for k, v in s["args"].items() if k != "note")
        extra = ""
        if s.get("warning"):
            extra += f'<p class="warn">Advarsel: {_e(s["warning"])}</p>'
        for ev in s.get("safety_events") or []:
            extra += f'<p class="safety">Sikkerhed ({_e(ev["kind"])}): {"tilladt" if ev["allowed"] else "afvist"}, {_e(ev["detail"])}</p>'
        if s.get("verification"):
            extra += f'<p class="verify">Målkontrol: {_e(json.dumps(s["verification"], ensure_ascii=False))}</p>'
        rows.append(f"""
<section class="step">
  <div class="shot">{_img(s.get("screenshot"))}</div>
  <div class="info">
    <h3>Skridt {s["number"]} <small>{s["duration"]} s</small></h3>
    <p><span class="tag">observe</span> {_e(s["url"])} — {_e(s["title"])}</p>
    <p><span class="tag">think</span> {_e(s["note"] or "–")}</p>
    <p><span class="tag">act</span> <code>{_e(s["tool"])}({_e(args)})</code></p>
    <p class="{"res" if s["ok"] else "res err"}">→ {_e(s["result"])}</p>
    {extra}
    <details><summary>Observation sendt til modellen</summary><pre>{_e(s["observation"])}</pre></details>
  </div>
</section>""")
    final = f"<h2>Slutside</h2>{_img(result.screenshot)}" if result.screenshot else ""
    return f"""<!DOCTYPE html>
<html lang="da"><head><meta charset="utf-8"><title>Trace: {_e(result.goal)}</title>
<style>
 body {{ font-family: system-ui, sans-serif; margin: 24px auto; max-width: 1200px; color: #222; }}
 .status {{ display: inline-block; padding: 2px 10px; border-radius: 4px; color: #fff; font-weight: 600; }}
 .ok {{ background: #1a7f37; }} .fail {{ background: #c62828; }}
 .meta {{ color: #555; font-size: 14px; }}
 .step {{ display: grid; grid-template-columns: 360px 1fr; gap: 16px; border-top: 1px solid #ddd; padding: 12px 0; }}
 .shot img {{ width: 360px; border: 1px solid #ccc; }}
 h2 + a img, body > a img {{ max-width: 600px; border: 1px solid #ccc; }}
 .tag {{ display: inline-block; width: 64px; font-size: 12px; color: #666; text-transform: uppercase; }}
 .res {{ color: #1a7f37; }} .err {{ color: #c62828; }}
 .warn {{ color: #b26a00; }} .safety {{ color: #6a1b9a; }} .verify {{ color: #0d47a1; font-size: 14px; }}
 pre {{ white-space: pre-wrap; background: #f6f6f6; padding: 8px; font-size: 12px; }}
 h3 small {{ color: #888; font-weight: normal; }}
</style></head><body>
<h1>Trace</h1>
{"".join(summary)}
{"".join(rows)}
{final}
</body></html>"""
