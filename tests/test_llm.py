"""Tester formen på API-kaldene uden netværk (falsk client)."""

import json
from types import SimpleNamespace as NS

from agent.config import AgentConfig
from agent.llm import ClaudeLLM
from agent.tools import TOOLS


class FakeMessages:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return self.response


def make_client(response):
    msgs = FakeMessages(response)
    return NS(messages=msgs, beta=NS(messages=msgs)), msgs


def usage():
    return NS(input_tokens=1200, output_tokens=80, cache_read_input_tokens=900, cache_creation_input_tokens=0)


def test_decide_request_shape_and_parsing():
    resp = NS(
        stop_reason="tool_use",
        usage=usage(),
        content=[
            NS(type="thinking", thinking=""),
            NS(type="tool_use", id="t1", name="click", input={"element_id": 3, "note": "n"}),
        ],
    )
    client, msgs = make_client(resp)
    llm = ClaudeLLM(AgentConfig(model="claude-sonnet-5-5"), client)
    d = llm.decide("system", [{"type": "text", "text": "hej"}], TOOLS)
    assert d.tool == "click" and d.args == {"element_id": 3, "note": "n"}
    assert d.usage.cache_read_tokens == 900

    call = msgs.calls[0]
    assert call["model"] == "claude-sonnet-5-5"
    assert call["tool_choice"] == {"type": "auto", "disable_parallel_tool_use": True}
    assert call["thinking"] == {"type": "adaptive"}
    assert call["output_config"] == {"effort": "medium"}
    assert call["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert call["fallbacks"] == "default" and call["betas"] == ["server-side-fallback-2026-07-01"]
    assert len(call["messages"]) == 1  # kun én user-besked pr. skridt
    assert all(t["strict"] and t["input_schema"]["additionalProperties"] is False for t in call["tools"])


def test_no_fallback_for_unsupported_model():
    resp = NS(stop_reason="end_turn", usage=usage(), content=[NS(type="text", text="hmm")])
    client, msgs = make_client(resp)
    d = ClaudeLLM(AgentConfig(model="claude-haiku-5-5"), client).decide("s", [], TOOLS)
    assert d.tool is None and d.text == "hmm"
    assert "fallbacks" not in msgs.calls[0]


def test_refusal_is_reported():
    resp = NS(stop_reason="refusal", usage=usage(), content=[], stop_details=NS(category="cyber"))
    client, _ = make_client(resp)
    d = ClaudeLLM(AgentConfig(model="claude-sonnet-5-5"), client).decide("s", [], TOOLS)
    assert d.refusal == "cyber"


def test_verify_uses_structured_output():
    payload = {"evidence_on_page": True, "answers_goal": False, "reason": "mangler størrelse"}
    resp = NS(stop_reason="end_turn", usage=usage(), content=[NS(type="text", text=json.dumps(payload))])
    client, msgs = make_client(resp)
    v, _ = ClaudeLLM(AgentConfig(model="claude-sonnet-5-5"), client).verify("mål", "svar", "bevis", "side", "http://x", True)
    assert not v.ok and v.reason == "mangler størrelse"
    fmt = msgs.calls[0]["output_config"]["format"]
    assert fmt["type"] == "json_schema" and fmt["schema"]["additionalProperties"] is False
    assert "fundet ordret" in msgs.calls[0]["messages"][0]["content"]


def test_env_file_is_loaded_but_never_overrides(tmp_path, monkeypatch):
    from agent.config import load_env_file

    env = tmp_path / ".env"
    env.write_text("# kommentar\nAGENT_TEST_A='fra-fil'\nexport AGENT_TEST_B=b\nAGENT_TEST_TOM=\n", encoding="utf-8")
    monkeypatch.delenv("AGENT_TEST_A", raising=False)
    monkeypatch.setenv("AGENT_TEST_B", "allerede-sat")
    loaded = load_env_file(env)
    import os

    assert loaded == ["AGENT_TEST_A"]
    assert os.environ["AGENT_TEST_A"] == "fra-fil"
    assert os.environ["AGENT_TEST_B"] == "allerede-sat"
    assert "AGENT_TEST_TOM" not in os.environ
    monkeypatch.delenv("AGENT_TEST_A")
    assert load_env_file(tmp_path / "findes-ikke") == []
