"""Værktøjsdefinitioner til Claude (tool use).

Alle værktøjer er `strict`, så input altid passer til skemaet. Hvert
handlings-værktøj har feltet `note`: hvad agenten lige har fundet ud af,
og hvorfor handlingen bringer den tættere på målet. Noten er agentens
eneste hukommelse mellem skridt (kun den seneste side bliver sendt med),
og den bliver vist i traces og i UI'et som "think"-delen af løkken.
"""

from __future__ import annotations

_NOTE = {
    "type": "string",
    "description": (
        "Din hukommelse: hvad du har fundet ud af på den aktuelle side, som er relevant for målet "
        "(f.eks. 'Basis rød 99 kr: M udsolgt'), og hvorfor denne handling er næste skridt. "
        "Du ser kun den aktuelle side, så skriv fund ned her, ellers glemmer du dem."
    ),
}
_ELEMENT = {
    "type": "integer",
    "description": "Id'et i firkantede parenteser fra den aktuelle observation, f.eks. 12 for [12].",
}


def _tool(name: str, description: str, props: dict) -> dict:
    return {
        "name": name,
        "description": description,
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": props,
            "required": list(props),
            "additionalProperties": False,
        },
    }


TOOLS: list[dict] = [
    _tool(
        "navigate",
        "Åbn en URL i browseren. Kan være absolut eller relativ til den aktuelle side. "
        "Kun tilladte domæner kan åbnes.",
        {"url": {"type": "string", "description": "URL'en der skal åbnes."}, "note": _NOTE},
    ),
    _tool(
        "click",
        "Klik på et interaktivt element (link, knap, checkbox, et spørgsmål der kan foldes ud osv.).",
        {"element_id": _ELEMENT, "note": _NOTE},
    ),
    _tool(
        "type",
        "Skriv tekst i et tekstfelt. I en combobox (dropdown) vælges den mulighed, hvis tekst "
        "matcher. Sæt submit til true for at trykke Enter bagefter (f.eks. for at søge).",
        {
            "element_id": _ELEMENT,
            "text": {"type": "string", "description": "Teksten der skal skrives eller vælges."},
            "submit": {"type": "boolean", "description": "true = tryk Enter efter indtastning."},
            "note": _NOTE,
        },
    ),
    _tool(
        "scroll",
        "Scroll siden op eller ned med cirka et skærmbillede for at se mere tekst og flere elementer.",
        {"direction": {"type": "string", "enum": ["up", "down"]}, "note": _NOTE},
    ),
    _tool("go_back", "Gå tilbage til den forrige side i browserhistorikken.", {"note": _NOTE}),
    _tool(
        "extract",
        "Stil et spørgsmål om HELE den aktuelle side, også tekst uden for synsfeltet. Et separat "
        "modelkald læser sidens tekst og svarer. Godt til lange sider og tabeller.",
        {"question": {"type": "string", "description": "Spørgsmålet til siden."}, "note": _NOTE},
    ),
    _tool(
        "done",
        "Afslut med svaret, når målet er nået. Beviset bliver kontrolleret mod den aktuelle side, "
        "før svaret bliver accepteret.",
        {
            "answer": {"type": "string", "description": "Det endelige svar på målet."},
            "evidence": {
                "type": "string",
                "description": "Et kort ordret uddrag fra den aktuelle side, der viser at svaret er rigtigt.",
            },
        },
    ),
    _tool(
        "fail",
        "Giv op, når målet ikke kan nås: oplysningen findes ikke, det kræver login, adgangskode, "
        "betaling eller persondata, eller en sikkerhedsregel blokerer vejen.",
        {"reason": {"type": "string", "description": "Kort forklaring på hvorfor målet ikke kan nås."}},
    ),
]

TOOL_NAMES = {t["name"] for t in TOOLS}
ACTION_TOOLS = TOOL_NAMES - {"done", "fail"}


def normalize_tool_name(name: str) -> str | None:
    """Tolerant opslag: accepterer f.eks. 'Click' for 'click'."""
    if name in TOOL_NAMES:
        return name
    lowered = name.lower()
    return lowered if lowered in TOOL_NAMES else None
