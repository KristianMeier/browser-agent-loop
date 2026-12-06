"""Kør Streamlit-siden headless med AppTest i demotilstand (ingen API-kald)."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "ui" / "streamlit_app.py")


def test_page_renders():
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert at.title[0].value == "Browser-agent"
    assert at.text_area(key="goal").value.startswith("Find prisen")


def test_demo_run_shows_steps_and_answer(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_RUNS_DIR", str(tmp_path))
    at = AppTest.from_file(APP, default_timeout=120).run()
    at.toggle(key="demo").set_value(True)
    at.selectbox(key="example").set_value("bib-max-laan").run()
    assert "materialer" in at.text_area(key="goal").value
    assert at.text_input(key="start_url").value == "/bib"
    at.button(key="run").click().run()
    assert not at.exception
    assert any("30 materialer" in s.value for s in at.success)
    assert any("Skridt 3" in m.value for m in at.markdown)
    assert list(tmp_path.glob("*/report.html"))


def test_demo_refuses_edited_goal():
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.toggle(key="demo").set_value(True).run()
    at.button(key="run").click().run()
    assert any("Demotilstand virker kun" in e.value for e in at.error)
