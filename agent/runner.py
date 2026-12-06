"""Én funktion, der kører agenten fra ende til anden. Bruges af CLI, Streamlit og eval."""

from __future__ import annotations

from contextlib import ExitStack
from typing import Callable

from agent.browser import BrowserSession
from agent.config import AgentConfig
from agent.llm import LLM, ClaudeLLM
from agent.loop import Agent, AgentResult, Step
from agent.safety import ConfirmFn, SafetyPolicy
from agent.trace import NullTracer, Tracer


def resolve_start_url(start_url: str | None, base_url: str | None) -> str | None:
    """En sti som '/shop' bliver gjort absolut mod testsitenes base-URL."""
    if base_url and (not start_url or start_url.startswith("/")):
        return base_url + (start_url or "/")
    return start_url


def run_goal(
    goal: str,
    start_url: str | None = None,
    *,
    config: AgentConfig,
    llm: LLM | None = None,
    confirm: ConfirmFn | None = None,
    on_step: Callable[[Step], None] | None = None,
    trace: bool = True,
    serve_testsites: bool = False,
    trace_name: str | None = None,
) -> AgentResult:
    with ExitStack() as stack:
        if serve_testsites:
            from testsites.server import serve

            start_url = resolve_start_url(start_url, stack.enter_context(serve()))
        safety = SafetyPolicy(config.allowed_domains, confirm)
        browser = stack.enter_context(BrowserSession.launch(config, safety))
        tracer = Tracer(config.runs_dir, trace_name) if trace else NullTracer()
        agent = Agent(browser, llm or ClaudeLLM(config), config, tracer, on_step)
        return agent.run(goal, start_url)
