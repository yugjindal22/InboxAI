"""
Central configuration for InboxAI's job-application engine.

Values are read from environment variables (``.env`` is loaded by the graph
module) with safe defaults, so the package works out of the box and can be
tuned without code changes. All persistent runtime data lives under a single
gitignored ``data/`` directory.
"""

import os
from dataclasses import dataclass, field
from typing import List, Optional


def _project_root() -> str:
    """Absolute path to the repository root (two levels up from this file)."""
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _env_bool(name: str, default: bool) -> bool:
    val = os.environ.get(name)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


@dataclass
class Signature:
    """Configurable email signature, auto-appended to composed messages."""

    name: str = field(default_factory=lambda: os.environ.get("INBOXAI_MY_NAME", ""))
    email: str = field(default_factory=lambda: os.environ.get("INBOXAI_MY_EMAIL", ""))
    phone: str = field(default_factory=lambda: os.environ.get("INBOXAI_MY_PHONE", ""))
    portfolio: str = field(default_factory=lambda: os.environ.get("INBOXAI_MY_PORTFOLIO", ""))
    github: str = field(default_factory=lambda: os.environ.get("INBOXAI_MY_GITHUB", ""))

    def render(self) -> str:
        """Render the signature as a plain-text block (empty if unconfigured)."""
        lines: List[str] = []
        if self.name:
            lines.append(self.name)
        contact = [c for c in (self.phone, self.email) if c]
        if contact:
            lines.append(" | ".join(contact))
        links = [link for link in (self.portfolio, self.github) if link]
        if links:
            lines.append(" | ".join(links))
        if not lines:
            return ""
        return "-- \n" + "\n".join(lines)


@dataclass
class Settings:
    """Top-level runtime settings."""

    data_dir: str = field(
        default_factory=lambda: os.environ.get(
            "INBOXAI_DATA_DIR", os.path.join(_project_root(), "data")
        )
    )
    # Rate limiting / send pacing for the queue (never burst, never look like a bot).
    max_sends_per_hour: int = field(
        default_factory=lambda: _env_int("INBOXAI_MAX_SENDS_PER_HOUR", 8)
    )
    min_spacing_seconds: int = field(
        default_factory=lambda: _env_int("INBOXAI_MIN_SPACING_SECONDS", 120)
    )
    max_spacing_seconds: int = field(
        default_factory=lambda: _env_int("INBOXAI_MAX_SPACING_SECONDS", 600)
    )
    # Optional send window (24h clock, local time). None disables the window.
    send_window_start_hour: Optional[int] = field(
        default_factory=lambda: (
            _env_int("INBOXAI_SEND_WINDOW_START", -1)
            if os.environ.get("INBOXAI_SEND_WINDOW_START")
            else None
        )
    )
    send_window_end_hour: Optional[int] = field(
        default_factory=lambda: (
            _env_int("INBOXAI_SEND_WINDOW_END", -1)
            if os.environ.get("INBOXAI_SEND_WINDOW_END")
            else None
        )
    )
    # Follow-up policy.
    followup_after_days: int = field(
        default_factory=lambda: _env_int("INBOXAI_FOLLOWUP_AFTER_DAYS", 5)
    )
    max_followups: int = field(default_factory=lambda: _env_int("INBOXAI_MAX_FOLLOWUPS", 1))
    # SAFE by default: composing an application creates a draft for review unless
    # the caller explicitly opts into auto-send.
    default_to_draft: bool = field(
        default_factory=lambda: _env_bool("INBOXAI_DEFAULT_TO_DRAFT", True)
    )

    signature: Signature = field(default_factory=Signature)

    @property
    def db_path(self) -> str:
        return os.path.join(self.data_dir, "inboxai.db")

    def ensure_data_dir(self) -> str:
        os.makedirs(self.data_dir, exist_ok=True)
        return self.data_dir


# Process-wide settings instance. Tests can construct their own Settings.
_settings: Optional[Settings] = None


def get_settings() -> Settings:
    """Return the process-wide Settings, creating it on first use."""
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def set_settings(settings: Settings) -> None:
    """Override the process-wide Settings (primarily for tests)."""
    global _settings
    _settings = settings
