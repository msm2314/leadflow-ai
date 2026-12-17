"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Centralized configuration for LeadFlow AI."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "LeadFlow AI"
    app_env: str = "development"
    log_level: str = "INFO"

    database_url: str = f"sqlite:///{BASE_DIR / 'leadflow.db'}"

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    llm_mode: str = "auto"  # auto | live | offline
    llm_timeout_seconds: float = 20.0
    llm_max_retries: int = 3

    qualification_prompt_version: str = "v2"
    followup_prompt_version: str = "v2"
    guardrail_prompt_version: str = "v1"

    scoring_rubric_version: str = "1.0.0"
    hot_threshold: int = 75
    warm_threshold: int = 45
    confidence_escalation_threshold: float = 0.55
    max_input_length: int = 4000
    max_automated_messages_per_lead: int = 3

    admin_api_key: str = "leadflow-admin-secret-change-me"

    prompts_dir: Path = BASE_DIR / "prompts"

    @property
    def has_live_gemini_key(self) -> bool:
        """Return True if a non-placeholder Gemini API key is configured."""
        key = (self.gemini_api_key or "").strip()
        return bool(key) and key != "your_gemini_api_key_here"


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
