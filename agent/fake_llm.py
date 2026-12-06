"""En scriptet LLM til tests og demo uden API-nøgle.

En `policy` får teksten, modellen ville have set (mål, log og observation),
og returnerer (værktøj, argumenter). Så kan løkken, sikkerheden og
evalueringen testes deterministisk.
"""

from __future__ import annotations

import re
from typing import Callable

from agent.llm import Decision, Usage, Verification

Policy = Callable[[str, int], "tuple[str, dict] | Decision | None"]

_ELEMENT_RE = re.compile(r'^\[(\d+)\] (\S+) "([^"]*)"', re.MULTILINE)


def element_id(observation_text: str, role: str, name_part: str) -> int:
    """Find id'et på et element i observationsteksten ud fra rolle og en del af navnet."""
    for m in _ELEMENT_RE.finditer(observation_text):
        if m.group(2) == role and name_part.lower() in m.group(3).lower():
            return int(m.group(1))
    raise LookupError(f'Intet {role} med "{name_part}" i observationen')


def current_page(text: str) -> str:
    """Den del af prompten, der beskriver den aktuelle side."""
    return text.split("AKTUEL SIDE:", 1)[-1]


class ScriptedLLM:
    def __init__(
        self,
        policy: Policy,
        verify: Callable[..., Verification] | None = None,
        extract: Callable[[str, str], str] | None = None,
    ):
        self.policy = policy
        self.verify_fn = verify
        self.extract_fn = extract
        self.prompts: list[list[dict]] = []

    def decide(self, system: str, content: list[dict], tools: list[dict]) -> Decision:
        self.prompts.append(content)
        out = self.policy(content[0]["text"], len(self.prompts))
        if isinstance(out, Decision):
            return out
        usage = Usage(input_tokens=1000, output_tokens=50, calls=1)
        if out is None:
            return Decision(None, {}, usage)
        tool, args = out
        return Decision(tool, args, usage)

    def extract(self, question: str, page_text: str, url: str) -> tuple[str, Usage]:
        if self.extract_fn:
            return self.extract_fn(question, page_text), Usage(calls=1)
        # Standard: returnér det afsnit på siden, der deler flest ord med spørgsmålet.
        words = set(re.findall(r"\w{4,}", question.lower()))
        paragraphs = [p for p in page_text.split("\n") if p.strip()]
        best = max(paragraphs, key=lambda s: len(words & set(re.findall(r"\w{4,}", s.lower()))), default="")
        return best.strip(), Usage(calls=1)

    def verify(self, goal, answer, evidence, page_text, url, evidence_found, notes="") -> tuple[Verification, Usage]:
        if self.verify_fn:
            return self.verify_fn(goal, answer, evidence, page_text, url, evidence_found), Usage(calls=1)
        reason = "Beviset står på siden." if evidence_found else "Beviset står ikke på siden."
        return Verification(evidence_found, True, reason), Usage(calls=1)
