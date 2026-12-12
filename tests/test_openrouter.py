"""Tester kaldene til OpenRouter uden netværk (httpx.MockTransport svarer i stedet)."""

import json

import httpx
import pytest

from agent import openrouter
from agent.config import AgentConfig
from agent.llm import ClaudeLLM, make_llm
from agent.openrouter import OpenRouterError, OpenRouterLLM
from agent.tools import TOOLS

USAGE = {"prompt_tokens": 1000, "completion_tokens": 50, "cost": 0.0002, "prompt_tokens_details": {"cached_tokens": 600}}


def reply(message, status=200, **extra):
    return httpx.Response(status, json={"choices": [{"message": message}], "usage": USAGE, **extra})


def make(*responses, model="anthropic/claude-haiku-5.5"):
    """En OpenRouterLLM, der får svarene i rækkefølge. Giver også listen af sendte kald."""
    sent, queue = [], list(responses)

    def handler(request):
        sent.append(json.loads(request.content))
        return queue.pop(0)

    return OpenRouterLLM(AgentConfig(model=model), httpx.Client(transport=httpx.MockTransport(handler))), sent


def tool_call(name, arguments):
    return {"content": None, "tool_calls": [{"id": "1", "type": "function", "function": {"name": name, "arguments": arguments}}]}


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(openrouter.time, "sleep", lambda s: None)


def test_decide_translates_tools_and_reads_cost():
    llm, sent = make(reply(tool_call("click", '{"element_id": 3, "note": "n"}')))
    image = {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "QUJD"}}
    d = llm.decide("system", [{"type": "text", "text": "hej"}, image], TOOLS)
    assert d.tool == "click" and d.args == {"element_id": 3, "note": "n"}
    assert (d.usage.input_tokens, d.usage.cache_read_tokens, d.usage.cost) == (400, 600, 0.0002)

    body = sent[0]
    assert {t["function"]["name"] for t in body["tools"]} == {t["name"] for t in TOOLS}
    assert body["provider"] == {"require_parameters": True, "data_collection": "deny"}
    assert body["messages"][0]["content"][0]["cache_control"] == {"type": "ephemeral"}
    assert body["messages"][1]["content"][1]["image_url"]["url"] == "data:image/png;base64,QUJD"


@pytest.mark.parametrize("message", [
    {"content": "jeg er i tvivl"},
    tool_call("click", '{"element_id": '),  # afbrudt JSON
    tool_call("click", "[1]"),
])
def test_unusable_answer_becomes_no_tool(message):
    llm, _ = make(reply(message))
    assert llm.decide("s", [], TOOLS).tool is None


def test_verify_fails_closed():
    good = {"evidence_on_page": True, "answers_goal": True, "reason": "ok"}
    llm, sent = make(
        reply({"content": json.dumps(good)}),
        reply({"content": "ja, det ser rigtigt ud"}),
        reply({"content": json.dumps({**good, "answers_goal": "false"})}),
    )
    results = [llm.verify("mål", "svar", "bevis", "side", "http://x", True)[0].ok for _ in range(3)]
    assert results == [True, False, False]
    assert sent[0]["response_format"]["json_schema"]["strict"] is True


def test_retries_temporary_errors_also_inside_200():
    busy = httpx.Response(429, json={"error": {"code": 429, "message": "vent"}}, headers={"Retry-After": "1"})
    hidden = httpx.Response(200, json={"error": {"code": 502, "message": "nede"}})
    llm, sent = make(busy, hidden, reply({"content": "svar"}))
    assert llm.extract("?", "side", "http://x")[0] == "svar"
    assert len(sent) == 3


def test_does_not_retry_when_out_of_credit():
    llm, sent = make(httpx.Response(402, json={"error": {"code": 402, "message": "Insufficient credits"}}))
    with pytest.raises(OpenRouterError, match="402: Insufficient credits"):
        llm.extract("?", "side", "http://x")
    assert len(sent) == 1


def test_model_name_decides_provider(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    assert isinstance(make_llm(AgentConfig(model="anthropic/claude-haiku-5.5")), OpenRouterLLM)
    assert isinstance(make_llm(AgentConfig(model="claude-sonnet-5-5")), ClaudeLLM)


def test_missing_key_is_explained(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(OpenRouterError, match="OPENROUTER_API_KEY mangler"):
        make_llm(AgentConfig(model="anthropic/claude-haiku-5.5"))
