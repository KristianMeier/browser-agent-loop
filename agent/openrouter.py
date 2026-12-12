"""Adapter til OpenRouter: én API-nøgle til mange modeller (Claude, DeepSeek, Qwen osv.).

Samme tre metoder som ClaudeLLM (decide, extract, verify), så løkken er ligeglad med,
hvem der svarer. OpenRouter bruger formatet "chat completions", og derfor bliver
værktøjerne oversat her. Prisen for hvert kald står i svaret (usage.cost, i dollars).

Dokumentation: https://openrouter.ai/docs/api-reference/overview
"""

from __future__ import annotations

import json
import os
import time

import httpx

from agent.config import AgentConfig
from agent.llm import (
    EXTRACT_SYSTEM, VERIFY_SCHEMA, VERIFY_SYSTEM, Decision, Usage, Verification, extract_prompt, verify_prompt,
)

URL = "https://openrouter.ai/api/v1/chat/completions"
RETRY_STATUS = {408, 429, 500, 502, 503}
ATTEMPTS = 3


class OpenRouterError(RuntimeError):
    pass


class OpenRouterLLM:
    def __init__(self, config: AgentConfig, client: httpx.Client | None = None):
        key = os.environ.get("OPENROUTER_API_KEY")
        if not key and client is None:
            raise OpenRouterError("OPENROUTER_API_KEY mangler. Skriv den i .env.")
        self.config = config
        self.client = client or httpx.Client(headers={"Authorization": f"Bearer {key}"}, timeout=90)

    # --- de tre metoder, løkken kender ----------------------------------------

    def decide(self, system: str, content: list[dict], tools: list[dict]) -> Decision:
        message, usage = self._chat(
            self.config.model, system, [_to_openai(part) for part in content],
            max_tokens=16000,
            effort=self.config.effort,
            tools=[
                {"type": "function", "function": {
                    "name": t["name"], "description": t["description"],
                    "parameters": t["input_schema"], "strict": True,
                }}
                for t in tools
            ],
            tool_choice="auto",
        )
        text = (message.get("content") or "").strip()
        if message.get("refusal"):
            return Decision(None, {}, usage, text=text, refusal="afvist af modellen")
        calls = message.get("tool_calls") or []
        if not calls:
            return Decision(None, {}, usage, text=text)
        call = calls[0]["function"]  # kalder modellen flere på én gang, bruger vi kun det første
        try:
            args = json.loads(call.get("arguments") or "{}")
        except json.JSONDecodeError:
            args = None
        if not isinstance(args, dict):  # løkken beder så modellen prøve igen
            return Decision(None, {}, usage, text=text)
        return Decision(call["name"], args, usage, text=text)

    def extract(self, question: str, page_text: str, url: str) -> tuple[str, Usage]:
        message, usage = self._chat(
            self.config.verifier, EXTRACT_SYSTEM, extract_prompt(question, page_text, url), max_tokens=8000, effort="low",
        )
        return (message.get("content") or "").strip(), usage

    def verify(
        self, goal: str, answer: str, evidence: str, page_text: str, url: str, evidence_found: bool,
        notes: str = "",
    ) -> tuple[Verification, Usage]:
        message, usage = self._chat(
            self.config.verifier, VERIFY_SYSTEM,
            verify_prompt(goal, answer, evidence, page_text, url, evidence_found, notes),
            max_tokens=8000, effort="low",
            response_format={"type": "json_schema", "json_schema": {
                "name": "kontrol", "strict": True, "schema": VERIFY_SCHEMA,
            }},
        )
        try:
            data = json.loads(message.get("content") or "")
            # "is True", så teksten "false" ikke kan komme til at godkende et svar
            verdict = Verification(data["evidence_on_page"] is True, data["answers_goal"] is True, str(data["reason"]))
        except (ValueError, KeyError, TypeError):
            verdict = Verification(False, False, "Kontrollen svarede ikke i det aftalte format.")
        return verdict, usage

    # --- selve kaldet -----------------------------------------------------------

    def _chat(self, model: str, system: str, user, *, max_tokens: int, effort: str, **extra) -> tuple[dict, Usage]:
        system_part: dict = {"type": "text", "text": system}
        if model.lstrip("~").startswith("anthropic/"):
            system_part["cache_control"] = {"type": "ephemeral"}  # de andre modeller cacher af sig selv
        body = {
            "model": model,
            "messages": [{"role": "system", "content": [system_part]}, {"role": "user", "content": user}],
            "max_tokens": max_tokens,
            "reasoning": {"effort": effort},
            # Brug kun udbydere, der forstår værktøjer og skema, og som ikke gemmer data til træning.
            "provider": {"require_parameters": True, "data_collection": "deny"},
            **extra,
        }
        data = self._post(body)
        return data["choices"][0]["message"], _usage(data.get("usage") or {})

    def _post(self, body: dict) -> dict:
        for attempt in range(1, ATTEMPTS + 1):
            wait = 2.0 ** attempt
            try:
                resp = self.client.post(URL, json=body)
            except httpx.TransportError as e:
                error, retry = f"ingen forbindelse ({type(e).__name__})", True
            else:
                try:
                    data = resp.json()
                except ValueError:
                    data = {}
                # En fejl kan også stå i et svar med status 200
                choice = (data.get("choices") or [{}])[0]
                err = data.get("error") or choice.get("error")
                if resp.status_code == 200 and not err and choice.get("message"):
                    return data
                err = err or {}
                code = err.get("code") or resp.status_code
                error = f"{code}: {err.get('message') or 'tomt svar'}"
                retry = code in RETRY_STATUS or resp.status_code == 200
                try:
                    wait = min(float(resp.headers.get("Retry-After", wait)), 20)
                except ValueError:
                    pass
            if not retry or attempt == ATTEMPTS:
                raise OpenRouterError(f"OpenRouter svarede {error}")
            time.sleep(wait)
        raise AssertionError("kan ikke nås")


def _to_openai(part: dict) -> dict:
    """Oversæt en indholdsblok (tekst eller screenshot) fra Anthropics format."""
    if part["type"] == "image":
        src = part["source"]
        return {"type": "image_url", "image_url": {"url": f"data:{src['media_type']};base64,{src['data']}"}}
    return {"type": "text", "text": part["text"]}


def _usage(u: dict) -> Usage:
    details = u.get("prompt_tokens_details") or {}
    cached = details.get("cached_tokens") or 0
    written = details.get("cache_write_tokens") or 0
    return Usage(
        # prompt_tokens er inklusive cache. Hos Anthropic er de talt for sig, så vi gør det samme.
        input_tokens=max(0, (u.get("prompt_tokens") or 0) - cached - written),
        output_tokens=u.get("completion_tokens") or 0,
        cache_read_tokens=cached,
        cache_write_tokens=written,
        calls=1,
        cost=u.get("cost") or 0.0,
    )
