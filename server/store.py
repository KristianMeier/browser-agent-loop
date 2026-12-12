"""Gemmer agentens kørsler i en SQLite-fil. Al SQL, der læser og skriver, står her."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from agent.loop import AgentResult, Step

SCHEMA = (Path(__file__).parent / "schema.sql").read_text(encoding="utf-8")
JSON_COLUMNS = ("elements", "args", "safety_events", "verification")


class Store:
    def __init__(self, path: Path | str):
        self.path = Path(path)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """En ny forbindelse pr. kald, da agenten og API'et kører i hver sin tråd."""
        c = sqlite3.connect(self.path, timeout=10)  # vent op til 10 s, hvis en anden tråd skriver
        try:
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA foreign_keys = ON")
            with c:  # gem ved succes, fortryd ved fejl
                yield c
        finally:
            c.close()

    def init(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as c:
            c.executescript(SCHEMA)

    def create_run(self, goal: str, start_url: str, mode: str, model: str | None = None) -> int:
        with self._connect() as c:
            return c.execute(
                "INSERT INTO runs (goal, start_url, mode, model) VALUES (?, ?, ?, ?)", (goal, start_url, mode, model)
            ).lastrowid

    def add_step(self, run_id: int, step: Step) -> None:
        shot = Path(step.screenshot).read_bytes() if step.screenshot else None
        args = {k: v for k, v in step.args.items() if k != "note"}
        with self._connect() as c:
            c.execute(
                "INSERT INTO steps (run_id, number, url, title, observation, elements, note, tool, args, result, ok,"
                " safety_events, verification, screenshot)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (run_id, step.number, step.url, step.title, step.observation, _json(step.elements), step.note,
                 step.tool, _json(args), step.result, step.ok, _json(step.safety_events),
                 _json(step.verification) if step.verification else None, shot),
            )

    def finish_run(self, run_id: int, result: AgentResult) -> None:
        with self._connect() as c:
            c.execute(
                "UPDATE runs SET status=?, answer=?, evidence=?, reason=?, input_tokens=?,"
                " output_tokens=?, cost_usd=?, seconds=? WHERE id=?",
                (result.status, result.answer, result.evidence, result.reason,
                 result.usage.input_tokens + result.usage.cache_read_tokens + result.usage.cache_write_tokens,
                 result.usage.output_tokens, result.usage.cost, result.seconds, run_id),
            )

    def fail_run(self, run_id: int, reason: str) -> None:
        with self._connect() as c:
            c.execute("UPDATE runs SET status='fail', reason=? WHERE id=?", (reason, run_id))

    def fail_unfinished(self) -> None:
        """Kørsler, der var i gang, da serveren stoppede, bliver aldrig færdige."""
        with self._connect() as c:
            c.execute("UPDATE runs SET status='fail', reason='Serveren blev genstartet under kørslen.' WHERE status='running'")

    def list_runs(self, limit: int = 50) -> list[dict]:
        with self._connect() as c:
            return [dict(r) for r in c.execute("SELECT * FROM runs ORDER BY id DESC LIMIT ?", (limit,))]

    def get_run(self, run_id: int) -> dict | None:
        """Kørslen med dens skridt. Screenshots hentes for sig, da de fylder meget."""
        with self._connect() as c:
            row = c.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
            if not row:
                return None
            steps = c.execute(
                "SELECT number, url, title, observation, elements, note, tool, args, result, ok, safety_events, verification,"
                " screenshot IS NOT NULL AS has_screenshot FROM steps WHERE run_id=? ORDER BY number",
                (run_id,),
            ).fetchall()
            return {**dict(row), "steps": [_step(s) for s in steps]}

    def get_screenshot(self, run_id: int, number: int) -> bytes | None:
        with self._connect() as c:
            row = c.execute("SELECT screenshot FROM steps WHERE run_id=? AND number=?", (run_id, number)).fetchone()
            return row["screenshot"] if row else None


def _json(value) -> str:
    return json.dumps(value, ensure_ascii=False)


def _step(row: sqlite3.Row) -> dict:
    """Fra SQLites tekst og tal tilbage til lister, ordbøger og ja/nej."""
    step = dict(row)
    for name in JSON_COLUMNS:
        step[name] = json.loads(step[name]) if step[name] else None
    step["ok"], step["has_screenshot"] = bool(step["ok"]), bool(step["has_screenshot"])
    return step
