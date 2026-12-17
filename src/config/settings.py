"""Platform settings read from the environment, and the fixed constants of the wake loop.

Values a deployment changes (models, providers, paths, the clock) come from `.env` through
`Settings`. Values that bound agent behaviour are constants here, so they are reviewed in code.
"""

from datetime import datetime, timedelta
from functools import cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

WORKER_INTERVAL_SECONDS = 2.0
RECURSION_LIMIT = 100
MODEL_CALLS_PER_WAKE = 25
TOOL_CALLS_PER_WAKE = 20
WAKE_TIMEOUT_SECONDS = 300
WAKE_LEASE = timedelta(minutes=10)
RETRY_BASE = timedelta(hours=1)
MAX_CONSECUTIVE_FAILURES = 3
REMINDER_BUSINESS_DAYS = (1, 3, 5)
MAX_OUTPUT_TOKENS = 8192
"""Per model call. The model profile's default (128k) would trip the SDK's long-request guard on non-streaming calls."""


class Settings(BaseSettings):
    """Environment configuration (SPEC section 5.1). Secrets stay in `.env`, never in the database."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    anthropic_api_key: SecretStr | None = None
    """Required by the API server (checked in the lifespan), not by the UI or scripts (decision 66)."""
    main_model: str = "anthropic:claude-sonnet-5-5"
    subagent_model: str = "anthropic:claude-haiku-5-5"
    classifier_model: str = "anthropic:claude-sonnet-5-5"

    email_provider: str = "stub"
    fax_provider: str = "stub"
    voice_provider: str = "stub"
    esign_provider: str = "stub"
    payments_provider: str = "stub"

    data_dir: Path = Path("var")
    clock_mode: Literal["sim", "real"] = "sim"
    sim_start: datetime = datetime.fromisoformat("2026-12-21T09:00:00+00:00")
    demo_scenario: str | None = None
    run_worker: bool = True
    browser_headless: bool = True
    chrome_path: str | None = None
    """The Chromium browser the portal sub-agents drive (Chrome, Edge or Brave); unset, Stagehand finds Chrome."""

    phoenix_endpoint: str | None = None
    phoenix_project: str = "hellocounsel-flow1"
    phoenix_host: str = "127.0.0.1"
    phoenix_working_dir: Path = Path("var/phoenix")

    api_host: str = "127.0.0.1"
    api_port: int = 8000
    log_level: str = "INFO"
    ui_origin: str = "http://127.0.0.1:8501"
    api_base_url: str = "http://127.0.0.1:8000"


@cache
def get_settings() -> Settings:
    """Return the process-wide settings, read once from the environment.

    Returns:
        Settings: the validated settings; a missing required value fails at startup.
    """
    return Settings()
