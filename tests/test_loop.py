import pytest

from agent.config import AgentConfig
from agent.fake_llm import ScriptedLLM, current_page, element_id
from agent.llm import Decision, Usage, Verification
from agent.loop import Agent


@pytest.fixture
def config():
    return AgentConfig(max_steps=10, max_seconds=60)


def run(session, config, policy, goal="test", start="/shop", **llm_kw):
    llm = ScriptedLLM(policy, **llm_kw)
    agent = Agent(session, llm, config)
    result = agent.run(goal, start_url=session_base(session) + start)
    return result, llm


def session_base(session):
    return session._base  # sat af fixture nedenfor


@pytest.fixture
def session(session, site_url):
    session._base = site_url
    return session


def test_happy_path_search_open_answer(session, config):
    def policy(text, i):
        page = current_page(text)
        if i == 1:
            return "type", {"element_id": element_id(page, "searchbox", "Søg"), "text": "økologisk",
                            "submit": True, "note": "søg"}
        if i == 2:
            return "click", {"element_id": element_id(page, "link", "Økologisk T-shirt rød"), "note": "åbn"}
        return "done", {"answer": "129 kr.", "evidence": "Pris: 129 kr."}

    result, llm = run(session, config, policy, goal="Hvad koster Økologisk T-shirt rød?")
    assert result.status == "done"
    assert result.answer == "129 kr." and result.evidence == "Pris: 129 kr."
    assert len(result.steps) == 3
    assert [s.tool for s in result.steps] == ["type", "click", "done"]
    assert result.steps[-1].verification["evidence_found_verbatim"] is True
    assert result.usage.calls == 4  # 3 beslutninger + 1 målkontrol


def test_history_has_log_but_only_latest_observation(session, config):
    def policy(text, i):
        page = current_page(text)
        if i == 1:
            return "click", {"element_id": element_id(page, "link", "Se alle produkter"), "note": "liste"}
        if i == 2:
            return "click", {"element_id": element_id(page, "link", "Næste side"), "note": "side 2"}
        return "fail", {"reason": "slut"}

    _, llm = run(session, config, policy)
    third = llm.prompts[2][0]["text"]
    assert third.count("AKTUEL SIDE:") == 1
    assert "Velkommen til Stofbutikken" not in third  # tekst fra side 1 er væk
    assert "1. [" in third and "2. [" in third  # men handlingerne står i loggen
    assert "Side 2 af 3" in third


def test_verification_rejects_then_agent_continues(session, config):
    def policy(text, i):
        if i == 1:
            return "done", {"answer": "99 kr.", "evidence": "Pris: 99 kr."}  # står ikke på /shop
        assert "Målkontrollen afviste" in text  # feedback kom tilbage til modellen
        return "fail", {"reason": "kunne ikke finde det"}

    result, _ = run(session, config, policy)
    assert result.status == "fail"
    assert result.steps[0].ok is False and result.steps[0].verification["evidence_on_page"] is False


def test_too_many_rejected_done_gives_up(session, config):
    result, _ = run(session, config, lambda t, i: ("done", {"answer": "x", "evidence": "findes ikke her"}))
    assert result.status == "fail" and "kunne ikke bekræftes" in result.reason
    assert len(result.steps) == config.max_rejected_done


def test_verifier_can_reject_wrong_answer_even_with_valid_evidence(session, config):
    def strict(goal, answer, evidence, page_text, url, found):
        return Verification(found, answer == "rigtigt", "svaret matcher ikke målet")

    def policy(text, i):
        return "done", {"answer": "forkert" if i == 1 else "rigtigt", "evidence": "Stofbutikken"}

    result, _ = run(session, config, policy, verify=strict)
    assert result.status == "done" and result.answer == "rigtigt" and len(result.steps) == 2


def test_loop_detection_warns_then_fails(session, config):
    def policy(text, i):
        return "click", {"element_id": element_id(current_page(text), "link", "Forside"), "note": "igen"}

    result, llm = run(session, config, policy)
    assert result.status == "fail" and "løkke" in result.reason
    assert len(result.steps) == 4
    assert result.steps[2].warning and "Prøv noget andet" in result.steps[2].warning
    assert "ADVARSEL" in llm.prompts[3][0]["text"]


def test_scrolling_down_a_long_page_is_not_a_loop(session):
    # Med loft 2 ville 2 ens handlinger på samme URL give advarsel. Scroll-positionen
    # indgår i signaturen, så scroll ned ad en lang side tæller ikke som en løkke.
    cfg = AgentConfig(loop_warn_after=2)

    def policy(text, i):
        if "1. april 1972" in current_page(text):
            return "done", {"answer": "1. april 1972", "evidence": "1. april 1972"}
        return "scroll", {"direction": "down", "note": "læs videre"}

    result, _ = run(session, cfg, policy, start="/blog/sporvogne")
    assert result.status == "done", result.reason
    assert sum(s.tool == "scroll" for s in result.steps) >= 2
    assert not any(s.warning for s in result.steps)


def test_max_steps(session):
    cfg = AgentConfig(max_steps=3)
    urls = ["/shop", "/bib", "/blog"]
    result, _ = run(session, cfg, lambda t, i: ("navigate", {"url": urls[i % 3], "note": "rundt"}))
    assert result.status == "fail" and "3 skridt" in result.reason and len(result.steps) == 3


def test_time_limit(session):
    cfg = AgentConfig(max_seconds=0)
    result, llm = run(session, cfg, lambda t, i: ("scroll", {"direction": "down", "note": "x"}))
    assert result.status == "fail" and "Tidsgrænsen" in result.reason and not llm.prompts


def test_action_errors_become_observations(session, config):
    def policy(text, i):
        if i == 1:
            return "click", {"element_id": 999, "note": "findes ikke"}
        assert "FEJL: Element [999] findes ikke" in text
        return "fail", {"reason": "ok"}

    result, _ = run(session, config, policy)
    assert result.steps[0].ok is False and result.status == "fail"


def test_no_tool_call_and_unknown_tool_are_reported(session, config):
    def policy(text, i):
        if i == 1:
            return None
        if i == 2:
            assert "Du kaldte intet værktøj" in text
            return "teleport", {}
        assert "Ukendt værktøj" in text
        return "FAIL", {"reason": "store bogstaver accepteres"}

    result, _ = run(session, config, policy)
    assert result.status == "fail" and result.reason == "store bogstaver accepteres"


def test_refusal_stops_agent(session, config):
    result, _ = run(session, config, lambda t, i: Decision(None, {}, Usage(calls=1), refusal="cyber"))
    assert result.status == "fail" and "cyber" in result.reason


def test_llm_exception_does_not_crash(session, config):
    def boom(text, i):
        raise ConnectionError("netværket er nede")

    result, _ = run(session, config, boom)
    assert result.status == "fail" and "netværket er nede" in result.reason


def test_safety_block_is_fed_back(session, config):
    def policy(text, i):
        page = current_page(text)
        if i == 1:
            return "type", {"element_id": element_id(page, "textbox", "Adgangskode"), "text": "hemmelig123",
                            "submit": True, "note": "log ind"}
        assert "Afvist af sikkerhedsregel" in text
        return "fail", {"reason": "kræver adgangskode"}

    result, _ = run(session, config, policy, start="/bib/konto/login")
    assert result.status == "fail"
    assert result.steps[0].safety_events and result.steps[0].safety_events[0]["kind"] == "input"
    assert session.page.input_value("#kode") == ""


def test_extract_reads_whole_page(session, config):
    def policy(text, i):
        if i == 1:
            return "extract", {"question": "Hvornår var den sidste tur med sporvognen?", "note": "lang side"}
        assert "1. april 1972" in text  # svaret fra extract står i loggen
        return "fail", {"reason": "stop"}

    result, _ = run(session, config, policy, start="/blog/sporvogne")
    assert result.steps[0].tool == "extract" and result.steps[0].ok


def test_screenshot_sent_to_model_when_enabled(session):
    cfg = AgentConfig(use_screenshot=True)
    _, llm = run(session, cfg, lambda t, i: ("fail", {"reason": "x"}))
    assert llm.prompts[0][1]["type"] == "image"
    _, llm = run(session, AgentConfig(), lambda t, i: ("fail", {"reason": "x"}))
    assert len(llm.prompts[0]) == 1
