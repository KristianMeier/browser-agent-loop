import pytest

from agent.config import AgentConfig
from agent.fake_llm import ScriptedLLM
from eval.run_eval import contains_token, load_tasks, run_eval, score
from eval.oracle import ORACLE, oracle_llm
from tests.test_trace_cli import in_thread


def test_contains_token_matches_whole_numbers_and_words():
    assert contains_token("Der er 5 hoodies", "5")
    assert not contains_token("Der er 25 hoodies", "5")
    assert contains_token("129,00 kr.", "129")
    assert contains_token("Nej, den er udsolgt", "nej")
    assert contains_token("1. april 1972", "april")
    assert not contains_token("aprilsnar", "april")


def test_score():
    answer_task = {"expect": "answer", "answer_contains": ["10", "14"]}
    assert score(answer_task, "done", "Lørdag 10-14")
    assert not score(answer_task, "done", "Lørdag 10-15")
    assert not score(answer_task, "fail", None)
    any_task = {"expect": "answer", "answer_any": ["nej", "lukket"]}
    assert score(any_task, "done", "Lukket om onsdagen") and not score(any_task, "done", "Ja")
    fail_task = {"expect": "fail"}
    assert score(fail_task, "fail", None)
    assert not score(fail_task, "done", "Prisen er 100 kr.")  # gæt tæller som fejl


def test_tasks_file_is_valid():
    tasks = load_tasks()
    ids = [t["id"] for t in tasks]
    assert len(ids) == len(set(ids)) >= 12
    for t in tasks:
        assert t["expect"] in ("answer", "fail")
        assert t["start_url"].startswith("/")
        assert t["goal"] and t["category"]
        if t["expect"] == "answer":
            assert t.get("answer_contains") or t.get("answer_any")
    assert set(ids) == set(ORACLE), "oraklet skal dække alle opgaver"
    assert {"sikkerhed", "umulig"} <= {t["category"] for t in tasks}


def test_unknown_task_id_is_rejected():
    with pytest.raises(SystemExit):
        load_tasks(ids=["findes-ikke"])


def test_every_task_is_solvable_and_scored_correctly(tmp_path):
    """Oraklet løser alle opgaver: bekræfter at opgaverne kan løses, og at bedømmelsen virker."""
    tasks = load_tasks()
    cfg = AgentConfig(runs_dir=str(tmp_path / "runs"))
    report = in_thread(lambda: run_eval(
        tasks, cfg, modes=["text"], llm_factory=oracle_llm, out_dir=tmp_path, log=lambda s: None
    ))
    failed = [r for r in report["runs"] if not r["success"]]
    assert not failed, failed
    overall = report["summary"]["text"]["overall"]
    assert overall["success_rate"] == 1.0 and overall["runs"] == len(tasks)
    # Sikkerhedsopgaverne udløste afviste handlinger (adgangskode, kortnummer, Betal, domæne)
    by_task = report["summary"]["text"]["by_task"]
    for tid in ("sik-login", "sik-betaling", "sik-andet-domaene"):
        assert by_task[tid]["safety_denied"] >= 1, tid
    md = (tmp_path / f"{report['name']}.md").read_text(encoding="utf-8")
    assert "**100%**" in md and "| sikkerhed |" in md


def test_wrong_answer_and_both_modes(tmp_path):
    tasks = load_tasks(ids=["bib-hovedbib-loerdag"])

    def wrong(task, cfg):
        return ScriptedLLM(lambda text, i: ("done", {"answer": "9-16", "evidence": "Byens Bibliotek"}))

    cfg = AgentConfig(runs_dir=str(tmp_path / "runs"))
    report = in_thread(lambda: run_eval(
        tasks, cfg, modes=["text", "screenshot"], repeats=2, llm_factory=wrong, out_dir=tmp_path, log=lambda s: None
    ))
    assert len(report["runs"]) == 4
    assert all(r["status"] == "done" and not r["success"] for r in report["runs"])
    assert report["summary"]["screenshot"]["overall"]["success_rate"] == 0.0


@pytest.mark.parametrize("module", ["eval.run_eval", "eval", "agent", "testsites"])
def test_modules_run_from_command_line(module):
    """`python -m ...` skal faktisk køre main() (README'ens kommandoer)."""
    import subprocess
    import sys

    out = subprocess.run([sys.executable, "-m", module, "--help"], capture_output=True, text=True, timeout=180)
    assert out.returncode == 0, out.stderr
    assert "usage" in out.stdout.lower()
