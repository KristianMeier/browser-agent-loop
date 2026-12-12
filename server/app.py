"""API'et mellem frontenden, agenten og databasen.

    uv run uvicorn server.app:app --port 8000

En kørsel tager tid, så POST /api/runs svarer med det samme med et id, og agenten
arbejder videre i en baggrundstråd. Hvert skridt bliver gemt i databasen, når det er
færdigt. Frontenden spørger GET /api/runs/{id} igen og igen og ser skridtene dukke op.
"""

from __future__ import annotations

import logging
import os
import tempfile
import threading
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel, Field

from agent.config import AgentConfig
from agent.runner import run_goal
from eval.oracle import oracle_llm
from eval.run_eval import load_tasks
from server.store import Store

log = logging.getLogger("uvicorn.error")

TASKS = {t["id"]: t for t in load_tasks()}
# Modellerne i menuen. Tallene er målt på 30 opgaver den 12. december 2026, se README.
MODELS = [
    {"id": "anthropic/claude-haiku-5.5", "name": "Claude Haiku 5.5",
     "note": "Standardvalget. Løste 29 af 30 opgaver til ca. 0,19 cent pr. opgave."},
    {"id": "qwen/qwen4-35b-a3b", "name": "Qwen4 35B",
     "note": "Det billige valg. Løste 29 af 30 opgaver til ca. 0,09 cent pr. opgave."},
    {"id": "z-ai/glm-5.3-flash", "name": "GLM 5.3 Flash",
     "note": "Den hurtigste i testen. Løste 29 af 30 opgaver til ca. 0,14 cent pr. opgave."},
]
store = Store(Path(__file__).parent.parent / "data" / "agent.db")  # ligger i repoet
busy = threading.Lock()  # én kørsel ad gangen: hver kørsel starter sin egen browser


class NewRun(BaseModel):
    mode: Literal["demo", "ai"] = "demo"
    model: str | None = None  # en af modellerne i MODELS
    task_id: str | None = None
    goal: str | None = Field(None, max_length=500)
    start_url: str = Field("/shop", pattern=r"^/([^/].*)?$", max_length=200)  # kun stier på testsitene


def testsites_url() -> str:
    """I Docker er testsitene en anden container. Uden Docker starter vi dem selv."""
    if url := os.environ.get("TESTSITES_URL"):
        return url.rstrip("/")
    from testsites.server import start

    url, _stop = start()
    return url


def ai_available() -> bool:
    return bool(os.environ.get("OPENROUTER_API_KEY"))


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.config = AgentConfig.load()  # læser også .env
    app.state.site = testsites_url()
    store.init()
    store.fail_unfinished()
    yield


app = FastAPI(title="Browser-agent", lifespan=lifespan)


def execute(run_id: int, goal: str, start_url: str, task: dict | None, model: str | None) -> None:
    """Kører i en baggrundstråd, fra browseren starter, til resultatet er gemt."""
    try:
        with tempfile.TemporaryDirectory() as tmp:  # screenshots ender i databasen
            config = replace(
                app.state.config, runs_dir=tmp, headless=True, model=model or app.state.config.model,
                verifier_model=None,
                viewport_width=960, viewport_height=700,  # mindre vindue, så teksten kan læses i frontenden
                allowed_domains=[urlparse(app.state.site).hostname],
            )
            result = run_goal(
                goal, app.state.site + start_url, config=config,
                llm=None if model else oracle_llm(task, config),  # uden model er det en demo
                on_step=lambda step: store.add_step(run_id, step),
            )
            store.finish_run(run_id, result)
    except Exception as e:  # noqa: BLE001 - kørslen må ikke blive hængende som "running"
        log.exception("Kørsel %s fejlede", run_id)
        store.fail_run(run_id, f"Kørslen fejlede: {type(e).__name__}. Se loggen med `docker compose logs api`.")
    finally:
        busy.release()


@app.get("/api/info")
def info() -> dict:
    config = app.state.config
    return {
        "ai_available": ai_available(),
        "models": MODELS,
        "max_steps": config.max_steps,
        "tasks": [{k: t[k] for k in ("id", "category", "goal", "start_url", "expect", "why")} for t in TASKS.values()],
    }


@app.post("/api/runs", status_code=201)
def create_run(new: NewRun) -> dict:
    task = TASKS.get(new.task_id) if new.task_id else None
    if new.task_id and not task:
        raise HTTPException(404, "Opgaven findes ikke.")
    if new.mode == "demo" and not task:
        raise HTTPException(400, "Demoen kan kun køre de faste opgaver. Vælg en AI-model for at skrive dit eget mål.")
    model = (new.model or MODELS[0]["id"]) if new.mode == "ai" else None
    if model and not ai_available():
        raise HTTPException(400, "Der er ingen API-nøgle. Skriv den i .env, og start containerne igen.")
    if model and model not in {m["id"] for m in MODELS}:
        raise HTTPException(400, "Den model kan ikke vælges her.")
    goal = task["goal"] if task else (new.goal or "").strip()
    if not goal:
        raise HTTPException(400, "Skriv et mål til agenten.")
    if not busy.acquire(blocking=False):
        raise HTTPException(409, "Agenten er allerede i gang. Vent, til den er færdig.")
    try:
        start_url = task["start_url"] if task else new.start_url
        run_id = store.create_run(goal, start_url, new.mode, model)
        threading.Thread(target=execute, args=(run_id, goal, start_url, task, model), daemon=True).start()
    except Exception:
        busy.release()
        raise
    return {"id": run_id}


@app.get("/api/runs")
def list_runs() -> list[dict]:
    return store.list_runs()


@app.get("/api/runs/{run_id}")
def get_run(run_id: int) -> dict:
    run = store.get_run(run_id)
    if not run:
        raise HTTPException(404, "Kørslen findes ikke.")
    return run


@app.get("/api/runs/{run_id}/steps/{number}/screenshot")
def screenshot(run_id: int, number: int) -> Response:
    png = store.get_screenshot(run_id, number)
    if not png:
        raise HTTPException(404, "Der er intet screenshot.")
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, max-age=86400"})
