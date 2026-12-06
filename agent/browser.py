"""Playwright-wrapper. Hver handling returnerer et ActionResult og kaster aldrig.

Fejl (element findes ikke, timeout, blokeret domæne) bliver til en tekst,
som løkken sender tilbage til modellen som en del af næste observation.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from typing import Iterator
from urllib.parse import urljoin

from playwright.sync_api import Browser, BrowserContext, Page, Route, sync_playwright
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from agent.config import AgentConfig
from agent.observe import ID_ATTR, Observation, full_page_text, observe
from agent.safety import SafetyPolicy

ACTION_TIMEOUT_MS = 4000
NAV_TIMEOUT_MS = 15000


@dataclass
class ActionResult:
    ok: bool
    message: str


class BrowserSession:
    def __init__(self, page: Page, safety: SafetyPolicy, text_limit: int = 3000, max_elements: int = 80):
        self.page = page
        self.safety = safety
        self.text_limit = text_limit
        self.max_elements = max_elements
        self.last_observation: Observation | None = None
        self.blocked_requests: list[str] = []
        self._inflight: set = set()
        self._install_guard(page.context)
        self._track_requests(page)

    # --- opsætning -----------------------------------------------------------

    @classmethod
    @contextmanager
    def launch(cls, config: AgentConfig, safety: SafetyPolicy) -> Iterator["BrowserSession"]:
        with sync_playwright() as pw:
            browser: Browser = pw.chromium.launch(headless=config.headless)
            context: BrowserContext = browser.new_context(
                viewport={"width": config.viewport_width, "height": config.viewport_height},
                locale="da-DK",
            )
            page = context.new_page()
            try:
                yield cls(page, safety, config.text_limit, config.max_elements)
            finally:
                context.close()
                browser.close()

    def _install_guard(self, context: BrowserContext) -> None:
        """Bloker al netværkstrafik til domæner, der ikke er tilladt (også fra JS og redirects)."""

        def guard(route: Route) -> None:
            url = route.request.url
            if self.safety.check_url(url, log=False).allowed:
                route.continue_()
            else:
                self.blocked_requests.append(url)
                self.safety.check_url(url)  # log hændelsen
                route.abort("blockedbyclient")

        context.route("**/*", guard)
        # Hvis et link åbner en ny fane, følger vi med til den.
        context.on("page", self._adopt_page)

    def _adopt_page(self, page: Page) -> None:
        self.page = page
        self._track_requests(page)

    def _track_requests(self, page: Page) -> None:
        """Hold styr på igangværende forespørgsler, så vi kan vente på fx fetch() efter et klik."""
        page.on("request", lambda r: self._inflight.add(r))
        page.on("requestfinished", lambda r: self._inflight.discard(r))
        page.on("requestfailed", lambda r: self._inflight.discard(r))

    # --- observation ---------------------------------------------------------

    def observe(self, screenshot: bool = False) -> Observation:
        self._settle()
        obs = observe(self.page, self.text_limit, self.max_elements, screenshot)
        self.last_observation = obs
        return obs

    def full_text(self) -> str:
        return full_page_text(self.page)

    def screenshot(self, path: str) -> None:
        self.page.screenshot(path=path, type="png")

    def _settle(self, max_wait_ms: int = 3000) -> None:
        """Vent til siden er indlæst, og der ikke er netværkstrafik i gang (fx fetch fra JS)."""
        try:
            self.page.wait_for_load_state("domcontentloaded", timeout=NAV_TIMEOUT_MS)
        except PlaywrightTimeout:
            return
        self.page.wait_for_timeout(50)  # giv event handlers tid til at starte forespørgsler
        waited = 0
        while self._inflight and waited < max_wait_ms:
            self.page.wait_for_timeout(50)
            waited += 50
        self.page.wait_for_timeout(50)  # giv JS tid til at opdatere DOM'en

    # --- handlinger ----------------------------------------------------------

    def _element(self, element_id: int) -> tuple[dict | None, str]:
        obs = self.last_observation
        if obs is None:
            return None, "Der er ingen observation endnu."
        info = obs.element(element_id)
        if info is None:
            valid = ", ".join(str(e["id"]) for e in obs.elements[:30]) or "ingen"
            return None, f"Element [{element_id}] findes ikke i den seneste observation. Gyldige id'er: {valid}."
        return info, ""

    def _blocked_since(self, before: int) -> str | None:
        new = self.blocked_requests[before:]
        return new[-1] if new else None

    def navigate(self, url: str) -> ActionResult:
        if self.last_observation and not url.startswith(("http://", "https://", "about:")):
            url = urljoin(self.last_observation.url, url)
        verdict = self.safety.check_url(url)
        if not verdict.allowed:
            return ActionResult(False, f"Afvist af sikkerhedsregel: {verdict.reason}.")
        try:
            resp = self.page.goto(url, timeout=NAV_TIMEOUT_MS, wait_until="domcontentloaded")
        except PlaywrightTimeout:
            return ActionResult(False, f"Timeout ved indlæsning af {url}.")
        except PlaywrightError as e:
            return ActionResult(False, f"Kunne ikke åbne {url}: {_short(e)}")
        status = resp.status if resp else None
        if status and status >= 400:
            return ActionResult(False, f"Siden svarede med HTTP {status}.")
        return ActionResult(True, f"Åbnede {self.page.url}.")

    def click(self, element_id: int) -> ActionResult:
        info, err = self._element(element_id)
        if info is None:
            return ActionResult(False, err)
        if info.get("disabled"):
            return ActionResult(False, f"Element [{element_id}] er deaktiveret.")
        verdict = self.safety.check_click(info)
        if not verdict.allowed:
            return ActionResult(False, f"Afvist af sikkerhedsregel: {verdict.reason}.")
        before_url, before_blocked = self.page.url, len(self.blocked_requests)
        try:
            self.page.locator(f'[{ID_ATTR}="{element_id}"]').click(timeout=ACTION_TIMEOUT_MS)
        except PlaywrightTimeout:
            return ActionResult(False, f"Timeout: kunne ikke klikke på [{element_id}] (måske skjult eller dækket).")
        except PlaywrightError as e:
            return ActionResult(False, f"Klik på [{element_id}] fejlede: {_short(e)}")
        self._settle()
        blocked = self._blocked_since(before_blocked)
        if blocked:
            return ActionResult(False, f"Navigationen til {blocked} blev blokeret: domænet er ikke tilladt.")
        desc = f'{info["role"]} "{info["name"]}"'
        if self.page.url != before_url:
            return ActionResult(True, f"Klikkede på {desc}. Ny side: {self.page.url}")
        return ActionResult(True, f"Klikkede på {desc}.")

    def type(self, element_id: int, text: str, submit: bool = False) -> ActionResult:
        info, err = self._element(element_id)
        if info is None:
            return ActionResult(False, err)
        verdict = self.safety.check_input(info, text)
        if not verdict.allowed:
            return ActionResult(False, f"Afvist af sikkerhedsregel: {verdict.reason}. Agenten må ikke indtaste det.")
        loc = self.page.locator(f'[{ID_ATTR}="{element_id}"]')
        try:
            if info["tag"] == "select":
                loc.select_option(label=text, timeout=ACTION_TIMEOUT_MS)
                done = f'Valgte "{text}" i {info["role"]} "{info["name"]}".'
            else:
                loc.fill(text, timeout=ACTION_TIMEOUT_MS)
                done = f'Skrev "{text}" i {info["role"]} "{info["name"]}".'
            if submit:
                before_blocked = len(self.blocked_requests)
                loc.press("Enter", timeout=ACTION_TIMEOUT_MS)
                self._settle()
                if self._blocked_since(before_blocked):
                    return ActionResult(False, done + " Afsendelsen blev blokeret: domænet er ikke tilladt.")
                done += f" Trykkede Enter. Side nu: {self.page.url}"
        except PlaywrightTimeout:
            return ActionResult(False, f"Timeout: kunne ikke skrive i [{element_id}].")
        except PlaywrightError as e:
            return ActionResult(False, f"Indtastning i [{element_id}] fejlede: {_short(e)}")
        return ActionResult(True, done)

    def scroll(self, direction: str) -> ActionResult:
        if direction not in ("up", "down"):
            return ActionResult(False, "direction skal være 'up' eller 'down'.")
        before = self.page.evaluate("() => window.scrollY")
        height = self.page.evaluate("() => window.innerHeight")
        delta = int(height * 0.8) * (1 if direction == "down" else -1)
        self.page.evaluate("(d) => window.scrollBy(0, d)", delta)
        self.page.wait_for_timeout(150)
        after = self.page.evaluate("() => window.scrollY")
        if after == before:
            edge = "bunden" if direction == "down" else "toppen"
            return ActionResult(False, f"Kan ikke scrolle længere: siden er allerede ved {edge}.")
        return ActionResult(True, f"Scrollede {direction} til {after} px.")

    def go_back(self) -> ActionResult:
        before = self.page.url
        try:
            self.page.go_back(timeout=NAV_TIMEOUT_MS, wait_until="domcontentloaded")
        except PlaywrightError as e:
            return ActionResult(False, f"Kunne ikke gå tilbage: {_short(e)}")
        if self.page.url == before:
            return ActionResult(False, "Der er ingen tidligere side at gå tilbage til.")
        return ActionResult(True, f"Gik tilbage til {self.page.url}.")


def _short(e: Exception) -> str:
    return str(e).strip().splitlines()[0][:200]
