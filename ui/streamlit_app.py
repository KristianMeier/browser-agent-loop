"""Streamlit-side: følg agenten live med screenshots.

    uv run streamlit run ui/streamlit_app.py

Agenten kører i en baggrundstråd (Playwrights sync-API skal have sin egen tråd).
Hvert skridt bliver sendt gennem en kø til siden, som opdaterer screenshot og log.
"""

from __future__ import annotations

import os
import queue
import sys
import threading
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from agent.config import AgentConfig  # noqa: E402
from agent.loop import AgentResult, Step  # noqa: E402
from agent.runner import resolve_start_url, run_goal  # noqa: E402
from eval.oracle import oracle_llm  # noqa: E402
from eval.run_eval import load_tasks  # noqa: E402
from testsites.server import start  # noqa: E402

st.set_page_config(page_title="Browser-agent", layout="wide")

TASKS = {t["id"]: t for t in load_tasks()}
CUSTOM = "__eget__"


@st.cache_resource
def testsites_url() -> str:
    """Testsitene kører, så længe Streamlit-processen lever."""
    url, _stop = start()
    return url


def pick_example() -> None:
    task = TASKS.get(st.session_state.example)
    if task:
        st.session_state.goal = task["goal"]
        st.session_state.start_url = task["start_url"]


def render_step(step: Step) -> None:
    with st.container(border=True):
        st.markdown(f"**Skridt {step.number}** · {step.duration} s")
        st.markdown(f"`observe` {step.url}")
        st.markdown(f"`think` {step.note or '–'}")
        st.markdown(f"`act` `{step.action_text()}`")
        (st.caption if step.ok else st.markdown)(("" if step.ok else ":red[") + step.result + ("" if step.ok else "]"))
        if step.warning:
            st.warning(step.warning)
        for ev in step.safety_events:
            text = f"Sikkerhed ({ev['kind']}): {ev['detail']}"
            (st.info if ev["allowed"] else st.error)(text)
        if step.verification:
            st.caption(f"Målkontrol: {step.verification['reason']}")
        with st.expander("Observation sendt til modellen"):
            st.code(step.observation, language=None)


def render_result(result: AgentResult) -> None:
    if result.status == "done":
        st.success(f"**Svar:** {result.answer}")
        st.info(f"**Bevis:** “{result.evidence}”  \n{result.final_url}")
    else:
        st.error(f"**Agenten gav op:** {result.reason}")
        if result.reason and ("authentication" in result.reason.lower() or "api_key" in result.reason.lower()):
            st.caption("Tip: kør `ant auth login`, eller sæt ANTHROPIC_API_KEY. Eller slå demotilstand til.")
    u = result.usage
    c = st.columns(4)
    c[0].metric("Skridt", len(result.steps))
    c[1].metric("Tid", f"{result.seconds:.1f} s")
    c[2].metric("Modelkald", u.calls)
    c[3].metric("Tokens ind / ud", f"{u.input_tokens:,} / {u.output_tokens:,}")
    if result.trace_dir:
        st.caption(f"Trace: {Path(result.trace_dir) / 'report.html'}")


# --- sidebar -----------------------------------------------------------------------

defaults = AgentConfig.load()
with st.sidebar:
    st.header("Indstillinger")
    demo = st.toggle(
        "Demotilstand", key="demo",
        help="Bruger referenceløsningen til eksempelopgaverne i stedet for Claude. Ingen API-kald.",
    )
    model = st.text_input("Model", defaults.model, disabled=demo)
    effort = st.selectbox("Effort", ["low", "medium", "high", "xhigh", "max"],
                          index=["low", "medium", "high", "xhigh", "max"].index(defaults.effort), disabled=demo)
    max_steps = st.number_input("Maks skridt", 1, 100, defaults.max_steps)
    use_screenshot = st.toggle("Send screenshot til modellen", defaults.use_screenshot)
    headless = st.toggle("Skjul browservinduet", defaults.headless)
    allow_confirm = st.toggle(
        "Tillad handlinger, der kræver bekræftelse", False,
        help="F.eks. klik på Betal eller Køb. Slået fra: de bliver altid afvist.",
    )
    st.caption(f"Tilladte domæner: {', '.join(defaults.allowed_domains)}")

# --- hovedside ---------------------------------------------------------------------

st.title("Browser-agent")
st.caption("mål → [observe → think → act] × N → done(svar, bevis) eller fail(årsag)")

st.selectbox(
    "Eksempelopgave", [CUSTOM, *TASKS], key="example", on_change=pick_example,
    format_func=lambda k: "Skriv dit eget mål" if k == CUSTOM else f"{TASKS[k]['category']}: {TASKS[k]['goal']}",
)
st.session_state.setdefault("goal", "Find prisen på den billigste røde t-shirt, der er på lager i størrelse M.")
st.session_state.setdefault("start_url", "/shop")
goal = st.text_area("Mål", key="goal", height=80)
start_url = st.text_input("Start-URL (en sti som /shop går til de lokale testsites)", key="start_url")
run_clicked = st.button("Kør agent", type="primary", key="run")

if run_clicked:
    config = replace(
        defaults, model=model, effort=effort, max_steps=int(max_steps),
        use_screenshot=use_screenshot, headless=headless,
        runs_dir=os.environ.get("AGENT_RUNS_DIR", defaults.runs_dir),
    )
    task = TASKS.get(st.session_state.example)
    if demo and (task is None or goal != task["goal"]):
        st.error("Demotilstand virker kun med en uændret eksempelopgave.")
        st.stop()
    llm = oracle_llm(task, config) if demo else None

    events: queue.Queue = queue.Queue()

    def worker() -> None:
        try:
            result = run_goal(
                goal, resolve_start_url(start_url, testsites_url()),
                config=config, llm=llm, confirm=lambda q: allow_confirm,
                on_step=lambda s: events.put(("step", s)),
            )
            events.put(("result", result))
        except Exception as e:  # noqa: BLE001
            events.put(("error", e))

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()

    left, right = st.columns([3, 2])
    with left:
        st.subheader("Browser")
        shot = st.empty()
        shot.info("Starter browseren ...")
    with right:
        st.subheader("Skridt")
        log = st.container()
    status = st.empty()
    status.caption("Agenten arbejder ...")

    result: AgentResult | None = None
    while result is None:
        try:
            kind, payload = events.get(timeout=0.2)
        except queue.Empty:
            if not thread.is_alive() and events.empty():
                break
            continue
        if kind == "step":
            if payload.screenshot:
                shot.image(payload.screenshot, caption=f"Skridt {payload.number}: {payload.url}")
            with log:
                render_step(payload)
        elif kind == "result":
            result = payload
        else:
            status.error(f"Kørslen fejlede: {payload}")
            st.stop()

    status.empty()
    if result is not None:
        if result.screenshot:
            shot.image(result.screenshot, caption=f"Slutside: {result.final_url}")
        render_result(result)
