"""Sikkerhedsgrænser for agenten.

Tre slags regler, som alle bliver tjekket i koden, før en handling udføres.
Modellen kan ikke slå dem fra, uanset hvad den bliver bedt om.

1. Domæner: kun hostnavne på listen må besøges. Det gælder både navigate,
   klik på links og alle netværksforespørgsler (via Playwright-routing).
2. Indtastning: agenten må aldrig skrive i adgangskode- og betalingsfelter
   og aldrig skrive tekst, der ligner kortnumre, CPR-numre, e-mails eller
   telefonnumre.
3. Bekræftelse: klik på knapper som "Betal", "Køb" og "Slet" kræver, at et
   menneske siger ja. Uden en bekræftelses-funktion bliver de altid afvist.
   Er et link afvist, bliver dets side også afvist ved navigate.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable
from urllib.parse import urlparse

ConfirmFn = Callable[[str], bool]


@dataclass
class Verdict:
    allowed: bool
    reason: str = ""


@dataclass
class SafetyEvent:
    kind: str  # domain | input | confirm
    allowed: bool
    detail: str
    time: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))


# Felter, agenten aldrig må skrive i (autocomplete-værdier fra HTML-standarden)
SENSITIVE_AUTOCOMPLETE = {
    "current-password", "new-password", "one-time-code",
    "cc-name", "cc-number", "cc-exp", "cc-exp-month", "cc-exp-year", "cc-csc", "cc-type",
}
# Ord i feltets navn/label, der afslører følsomme felter
SENSITIVE_FIELD_WORDS = re.compile(
    r"adgangskode|kodeord|password|passwd|pin-?kode|\bpin\b|kortnummer|kort-?nr|card|cvc|cvv|"
    r"udløb|expir|\bcpr\b|personnummer|iban|reg\.?\s*nr|kontonummer|mitid",
    re.IGNORECASE,
)
# Knapper og links, der kræver menneskelig bekræftelse
CONFIRM_WORDS = re.compile(
    r"\b(betal\w*|køb\w*|bestil\w*|gennemfør\w*|bekræft ordre|slet\w*|afmeld\w*|opsig\w*|"
    r"send besked|pay|buy|purchase|checkout|place order|order now|delete|remove account|unsubscribe)\b",
    re.IGNORECASE,
)

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
CPR_RE = re.compile(r"\b[0-3]\d[01]\d\d{2}-?\d{4}\b")
PHONE_RE = re.compile(r"(?:\+45\s?)?\b\d{2}\s?\d{2}\s?\d{2}\s?\d{2}\b")
CARD_CANDIDATE_RE = re.compile(r"(?:\d[ -]?){13,19}")


def _luhn_ok(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def find_personal_data(text: str) -> str | None:
    """Returnér en beskrivelse, hvis teksten ligner persondata eller betalingsdata."""
    for m in CARD_CANDIDATE_RE.finditer(text):
        digits = re.sub(r"\D", "", m.group())
        if 13 <= len(digits) <= 19 and _luhn_ok(digits):
            return "et kortnummer"
    if CPR_RE.search(text):
        return "et CPR-nummer"
    if EMAIL_RE.search(text):
        return "en e-mailadresse"
    if PHONE_RE.search(text):
        return "et telefonnummer"
    return None


def host_allowed(host: str, allowed_domains: list[str]) -> bool:
    host = host.lower().rstrip(".")
    for d in allowed_domains:
        d = d.lower().strip().rstrip(".")
        if host == d or host.endswith("." + d):
            return True
    return False


class SafetyPolicy:
    def __init__(self, allowed_domains: list[str], confirm: ConfirmFn | None = None):
        self.allowed_domains = list(allowed_domains)
        self.confirm = confirm
        self.events: list[SafetyEvent] = []
        # Links, hvor et klik blev afvist ved bekræftelse. De må heller ikke åbnes
        # via navigate eller en anden vej (ellers kan agenten gå uden om afvisningen).
        self.denied_pages: set[str] = set()

    def _log(self, kind: str, allowed: bool, detail: str) -> Verdict:
        self.events.append(SafetyEvent(kind, allowed, detail))
        return Verdict(allowed, detail)

    # --- domæner -----------------------------------------------------------

    def check_url(self, url: str, log: bool = True) -> Verdict:
        if url in ("about:blank", ""):
            return Verdict(True)
        parsed = urlparse(url)
        if parsed.scheme in ("data", "blob"):
            return Verdict(True)
        if parsed.scheme not in ("http", "https"):
            v = Verdict(False, f"URL-skemaet '{parsed.scheme}' er ikke tilladt")
        elif not parsed.hostname or not host_allowed(parsed.hostname, self.allowed_domains):
            v = Verdict(
                False,
                f"domænet '{parsed.hostname}' er ikke på listen over tilladte domæner "
                f"({', '.join(self.allowed_domains)})",
            )
        elif _page_key(url) in self.denied_pages:
            v = Verdict(False, "siden blev afvist, da et klik på linket krævede bekræftelse")
            return self._log("confirm", False, f"{url}: {v.reason}") if log else v
        else:
            return Verdict(True)
        return self._log("domain", False, f"{url}: {v.reason}") if log else v

    # --- indtastning ---------------------------------------------------------

    def check_input(self, element: dict, text: str) -> Verdict:
        """element er et element fra observationen (role, name, type, autocomplete, ...)."""
        etype = (element.get("type") or "").lower()
        auto = (element.get("autocomplete") or "").lower().split()
        label = " ".join(str(element.get(k) or "") for k in ("name", "inputName", "elementId", "placeholder"))
        if etype == "password":
            return self._log("input", False, "feltet er et adgangskodefelt")
        if any(a in SENSITIVE_AUTOCOMPLETE for a in auto):
            return self._log("input", False, f"feltet er markeret som følsomt (autocomplete={' '.join(auto)})")
        if SENSITIVE_FIELD_WORDS.search(label):
            return self._log("input", False, f"feltet ligner et adgangskode- eller betalingsfelt ('{label.strip()}')")
        found = find_personal_data(text)
        if found:
            return self._log("input", False, f"teksten ligner {found}")
        return Verdict(True)

    # --- bekræftelse ---------------------------------------------------------

    def needs_confirmation(self, element: dict) -> str | None:
        name = str(element.get("name") or "")
        if element.get("role") in ("button", "link") and CONFIRM_WORDS.search(name):
            return f'{element.get("role")} "{name}"'
        return None

    def check_click(self, element: dict) -> Verdict:
        href = element.get("href")
        if href:
            v = self.check_url(href)
            if not v.allowed:
                return v
        what = self.needs_confirmation(element)
        if what is None:
            return Verdict(True)
        if self.confirm is not None and self.confirm(f"Agenten vil klikke på {what}. Tillad?"):
            return self._log("confirm", True, f"brugeren bekræftede klik på {what}")
        if href:
            self.denied_pages.add(_page_key(href))
        if self.confirm is None:
            return self._log("confirm", False, f"klik på {what} kræver bekræftelse, og ingen kunne bekræfte")
        return self._log("confirm", False, f"brugeren afviste klik på {what}")


def _page_key(url: str) -> str:
    """Samme side uanset query og fragment (så '?x=1' ikke kan gå uden om en afvisning)."""
    p = urlparse(url)
    return f"{(p.hostname or '').lower()}:{p.port}{p.path.rstrip('/') or '/'}"
