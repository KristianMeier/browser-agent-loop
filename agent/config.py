"""Konfiguration. Standardværdier her, kan overskrives fra agent.toml og CLI."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path

DEFAULT_CONFIG_FILE = Path("agent.toml")


@dataclass
class AgentConfig:
    # Model
    model: str = "claude-sonnet-5-5"
    verifier_model: str | None = None  # None = samme som model
    effort: str = "medium"  # low | medium | high | xhigh | max
    server_fallback: bool = True  # server-side fallback ved refusal (beta)

    # Løkken
    max_steps: int = 20
    max_seconds: float = 300.0
    loop_warn_after: int = 3  # samme URL+handling så mange gange giver en advarsel; én mere giver fail
    max_rejected_done: int = 3  # så mange afviste done-forsøg, før agenten giver op

    # Observation
    text_limit: int = 3000
    max_elements: int = 80
    use_screenshot: bool = False
    viewport_width: int = 1280
    viewport_height: int = 900

    # Sikkerhed
    allowed_domains: list[str] = field(default_factory=lambda: ["127.0.0.1"])

    # Browser og logning
    headless: bool = True
    runs_dir: str = "runs"

    @property
    def verifier(self) -> str:
        return self.verifier_model or self.model

    @classmethod
    def load(cls, path: Path | None = None, **overrides: object) -> "AgentConfig":
        """Læs agent.toml (hvis den findes) og læg overrides ovenpå. None ignoreres."""
        values: dict[str, object] = {}
        path = path or DEFAULT_CONFIG_FILE
        if path.exists():
            with path.open("rb") as f:
                values.update(tomllib.load(f))
        values.update({k: v for k, v in overrides.items() if v is not None})
        known = {f.name for f in fields(cls)}
        unknown = set(values) - known
        if unknown:
            raise ValueError(f"Ukendte config-nøgler: {sorted(unknown)}")
        return cls(**values)  # type: ignore[arg-type]
