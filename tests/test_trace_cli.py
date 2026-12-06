import json
import threading
from pathlib import Path

from agent import cli
from agent.config import AgentConfig
from agent.fake_llm import ScriptedLLM, current_page, element_id
from agent.loop import Agent
from agent.trace import Tracer, slugify


def in_thread(fn):
    """Kør fn i en ny tråd. Playwrights sync-API kan ikke startes to gange i samme tråd,
    og pytest-playwright har allerede en kørende i hovedtråden."""
    box = {}

    def target():
        try:
            box["value"] = fn()
        except BaseException as e:  # noqa: BLE001
            box["error"] = e

    t = threading.Thread(target=target)
    t.start()
    t.join(timeout=120)
    if "error" in box:
        raise box["error"]
    return box["value"]


def faq_policy(text, i):
    page = current_page(text)
    if "30 materialer" in page:
        return "done", {"answer": "30", "evidence": "op til 30 materialer"}
    return "click", {"element_id": element_id(page, "button", "Hvor mange materialer"), "note": "fold ud"}


def test_slugify():
    assert slugify("Find prisen på den røde t-shirt") == "find-prisen-paa-den-roede-t-shirt"
    assert len(slugify("x" * 100)) == 40


def test_tracer_writes_files(session, site_url, tmp_path):
    tracer = Tracer(tmp_path)
    agent = Agent(session, ScriptedLLM(faq_policy), AgentConfig(), tracer)
    result = agent.run("Hvor mange materialer kan man låne?", site_url + "/bib/faq")
    assert result.status == "done"
    d = Path(result.trace_dir)
    assert d.parent == tmp_path
    lines = (d / "trace.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    first = json.loads(lines[0])
    assert first["tool"] == "click" and first["note"] == "fold ud" and "AKTUEL" not in first["observation"]
    assert (d / "step-01.png").exists() and (d / "final.png").exists()
    res = json.loads((d / "result.json").read_text(encoding="utf-8"))
    assert res["status"] == "done" and res["steps"] == 2
    report = (d / "report.html").read_text(encoding="utf-8")
    assert "DONE" in report and "fold ud" in report and "step-01.png" in report
    assert json.loads((d / "meta.json").read_text(encoding="utf-8"))["config"]["model"] == "claude-sonnet-5-5"


def test_cli_end_to_end(tmp_path, capsys):
    argv = ["Hvor mange materialer kan man låne?", "--testsites", "--start-url", "/bib/faq",
            "--no-confirm", "--runs-dir", str(tmp_path)]
    code = in_thread(lambda: cli.main(argv, llm=ScriptedLLM(faq_policy)))
    out = capsys.readouterr().out
    assert code == 0
    assert "--- Skridt 1" in out and "think    fold ud" in out
    assert "DONE   30" in out and "report.html" in out


def test_cli_fail_exit_code_and_confirm_denied(tmp_path, capsys):
    def policy(text, i):
        page = current_page(text)
        if i == 1:
            return "click", {"element_id": element_id(page, "button", "Betal nu"), "note": "betal"}
        return "fail", {"reason": "betaling kræver bekræftelse"}

    argv = ["Betal", "--testsites", "--start-url", "/shop/betaling", "--no-confirm", "--runs-dir", str(tmp_path)]
    code = in_thread(lambda: cli.main(argv, llm=ScriptedLLM(policy)))
    out = capsys.readouterr().out
    assert code == 1
    assert "SIKKERHED (confirm): afvist" in out and "FAIL   betaling kræver bekræftelse" in out
