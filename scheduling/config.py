"""Configuration loading for the scheduling pipeline.

Reads settings from environment variables (via ``.env`` file) and
provides a frozen :class:`Settings` dataclass for the pipeline.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

from dotenv import load_dotenv


class ConfigError(Exception):
    """Raised when required configuration is missing or invalid."""

    pass


@dataclass(frozen=True)
class Settings:
    """Application settings loaded from environment variables.

    Attributes:
        gemini_api_key: API key for the Gemini LLM service.
        google_account_email: Google account email for calendar access.
        owner_name: Default display name of the calendar owner.
        log_level: Logging level (default ``"INFO"``).
        timezone: IANA timezone string (default ``"America/Chicago"``).
        memory_db_path: Path to the SQLite memory database.
    """

    gemini_api_key: str
    google_account_email: str
    owner_name: str
    log_level: str = "INFO"
    timezone: str = "America/Chicago"
    memory_db_path: str = ""


def load_settings() -> Settings:
    """Load application settings from environment variables.

    Reads ``.env`` file if present, then validates that all required
    variables are set.

    Returns:
        A frozen :class:`Settings` instance.

    Raises:
        ConfigError: If a required environment variable is missing.
    """
    load_dotenv()

    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not gemini_key:
        raise ConfigError("GEMINI_API_KEY environment variable is required")

    google_email = os.environ.get("GOOGLE_ACCOUNT_EMAIL", "").strip()
    owner_name = os.environ.get("OWNER_NAME", "").strip()

    if not owner_name:
        raise ConfigError("OWNER_NAME environment variable is required")

    return Settings(
        gemini_api_key=gemini_key,
        google_account_email=google_email,
        owner_name=owner_name,
        log_level=os.environ.get("LOG_LEVEL", "INFO").strip(),
        timezone=os.environ.get("TIMEZONE", "America/Chicago").strip(),
        memory_db_path=os.environ.get("MEMORY_DB_PATH", "").strip(),
    )


def load_memory_settings() -> str:
    """Load memory database path from environment.

    Returns:
        The resolved memory DB file path.

    Raises:
        ConfigError: If required settings are missing.
    """
    settings = load_settings()
    if settings.memory_db_path:
        return settings.memory_db_path
    slug = _slugify_owner(settings.owner_name)
    return f"data/memory_{slug}.db"


def _slugify_owner(name: str) -> str:
    """Convert an owner name to a filesystem-safe slug.

    Args:
        name: The owner's display name.

    Returns:
        A lowercase, hyphenated slug.
    """
    slug = name.lower().strip()
    slug = re.sub(r"[^a-z0-9]+", "-", slug)
    return slug.strip("-")
