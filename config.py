"""
app/core/config.py
------------------
Central configuration using Pydantic BaseSettings.
All values are read from environment variables (or .env file).
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Application ──────────────────────────────────────────
    app_env: Literal["development", "staging", "production"] = "development"
    app_secret_key: str = "dev-secret-change-me"
    log_level: str = "INFO"
    app_title: str = "FIR Assistant API"
    app_version: str = "1.0.0"

    # ── Database ─────────────────────────────────────────────
    database_url: str = Field(
        default="postgresql+asyncpg://fir_user:fir_password@localhost:5432/fir_db"
    )
    database_pool_size: int = 10
    database_max_overflow: int = 20

    # ── OpenRouter ───────────────────────────────────────────
    # Get your key at https://openrouter.ai/keys
    openrouter_api_key: str = Field(default="sk-or-placeholder")
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    # LLM model — any model available on openrouter.ai/models
    # Free options: "mistralai/mistral-7b-instruct" or "google/gemma-3-27b-it:free"
    # Recommended: "mistralai/mistral-large" or "anthropic/claude-3.5-sonnet"
    openrouter_llm_model: str = "mistralai/mistral-large"
    openrouter_llm_temperature: float = 0.1
    # OpenAI Whisper is still used for speech-to-text (no OpenRouter equivalent)
    openai_api_key: str = Field(default="sk-placeholder")
    openai_whisper_model: str = "whisper-1"

    # ── Twilio ───────────────────────────────────────────────
    twilio_account_sid: str = Field(default="AC_placeholder")
    twilio_auth_token: str = Field(default="placeholder")
    twilio_whatsapp_number: str = "whatsapp:+14155238886"

    # ── Google Maps ──────────────────────────────────────────
    google_maps_api_key: str = Field(default="placeholder")

    # ── Rate Limits ──────────────────────────────────────────
    max_requests_per_minute: int = 30
    max_audio_size_mb: int = 25

    @field_validator("openrouter_llm_temperature")
    @classmethod
    def validate_temperature(cls, v: float) -> float:
        if not 0.0 <= v <= 2.0:
            raise ValueError("Temperature must be between 0.0 and 2.0")
        return v

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached singleton Settings instance."""
    return Settings()
