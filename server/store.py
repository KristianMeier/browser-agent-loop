"""Gemmer agentens kørsler i Postgres. Al SQL, der læser og skriver, står her."""

from __future__ import annotations

from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from agent.loop import AgentResult, Step

SCHEMA = (Path(__file__).parent / "schema.sql").read_text(encoding="utf-8")


class Store:
    def __init__(self, dsn: str):
        self.dsn = dsn

    def _connect(self) -> psycopg.Connection:
        return psycopg.connect(self.dsn, row_factory=dict_row)

    def init(self) -> None:
        with self._connect() as c:
            c.execute(SCHEMA)

    def create_run(self, goal: str, start_url: str, mode: str, model: str | None = None) -> int:
        with self._connect() as c:
            row = c.execute(
                "INSERT INTO runs (goal, start_url, mode, model) VALUES (%s, %s, %s, %s) RETURNING id",
                (goal, start_url, mode, model),
            ).fetchone()
            return row["id"]

    def add_step(self, run_id: int, step: Step) -> None:
        shot = Path(step.screenshot).read_bytes() if step.screenshot else None
        with self._connect() as c:
            c.execute(
                "INSERT INTO steps (run_id, number, url, title, observation, elements, note, tool, args, result, ok,"
                " safety_events, verification, screenshot)"
                " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (run_id, step.number, step.url, step.title, step.observation, Jsonb(step.elements), step.note,
                 step.tool, Jsonb({k: v for k, v in step.args.items() if k != "note"}), step.result, step.ok, Jsonb(step.safety_events),
                 Jsonb(step.verification) if step.verification else None, shot),
            )

    def finish_run(self, run_id: int, result: AgentResult) -> None:
        with self._connect() as c:
            c.execute(
                "UPDATE runs SET status=%s, answer=%s, evidence=%s, reason=%s, input_tokens=%s,"
                " output_tokens=%s, cost_usd=%s, seconds=%s WHERE id=%s",
                (result.status, result.answer, result.evidence, result.reason,
                 result.usage.input_tokens + result.usage.cache_read_tokens + result.usage.cache_write_tokens,
                 result.usage.output_tokens, result.usage.cost, result.seconds, run_id),
            )

    def fail_run(self, run_id: int, reason: str) -> None:
        with self._connect() as c:
            c.execute("UPDATE runs SET status='fail', reason=%s WHERE id=%s", (reason, run_id))

    def fail_unfinished(self) -> None:
        """Kørsler, der var i gang, da serveren stoppede, bliver aldrig færdige."""
        with self._connect() as c:
            c.execute("UPDATE runs SET status='fail', reason='Serveren blev genstartet under kørslen.' WHERE status='running'")

    def list_runs(self, limit: int = 50) -> list[dict]:
        with self._connect() as c:
            return c.execute("SELECT * FROM runs ORDER BY id DESC LIMIT %s", (limit,)).fetchall()

    def get_run(self, run_id: int) -> dict | None:
        """Kørslen med dens skridt. Screenshots hentes for sig, da de fylder meget."""
        with self._connect() as c:
            run = c.execute("SELECT * FROM runs WHERE id=%s", (run_id,)).fetchone()
            if run:
                run["steps"] = c.execute(
                    "SELECT number, url, title, observation, elements, note, tool, args, result, ok, safety_events, verification,"
                    " screenshot IS NOT NULL AS has_screenshot FROM steps WHERE run_id=%s ORDER BY number",
                    (run_id,),
                ).fetchall()
            return run

    def get_screenshot(self, run_id: int, number: int) -> bytes | None:
        with self._connect() as c:
            row = c.execute(
                "SELECT screenshot FROM steps WHERE run_id=%s AND number=%s", (run_id, number)
            ).fetchone()
            return bytes(row["screenshot"]) if row and row["screenshot"] else None
