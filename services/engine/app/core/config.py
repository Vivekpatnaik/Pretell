from functools import lru_cache
import os
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


_ENV_FILES: tuple[str, ...] = (".env", "services/engine/.env")
_PRETELL_DATA_DIR = os.environ.get("PRETELL_DATA_DIR", "").strip()
if _PRETELL_DATA_DIR:
    _ENV_FILES = (*_ENV_FILES, os.path.join(_PRETELL_DATA_DIR, ".env"))


class Settings(BaseSettings):
    """Server-side configuration. Never expose to frontend bundles."""

    model_config = SettingsConfigDict(
        env_file=_ENV_FILES,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    engine_env: str = Field(default="development")
    engine_host: str = Field(default="127.0.0.1")
    engine_port: int = Field(default=8000)
    cors_origins: str = Field(
        default="http://127.0.0.1:3000,http://localhost:3000,https://pretell.vercel.app"
    )
    trusted_hosts: str = Field(
        default="127.0.0.1,localhost,testserver,*.onrender.com"
    )
    engine_api_key: str = Field(default="")
    rate_limit_rpm: int = Field(default=900, ge=20, le=5000)

    # Safety hard-locks: live trading is disabled by default.
    live_trading_enabled: bool = Field(default=False)
    default_execution_mode: Literal["paper", "live"] = Field(default="paper")

    # Free Live Broker APIs (Private - Server Only)
    live_broker_provider: Literal["none", "dhan", "upstox", "alpaca"] = Field(default="none")
    dhan_client_id: str = Field(default="")
    dhan_access_token: str = Field(default="")
    upstox_access_token: str = Field(default="")
    alpaca_api_key: str = Field(default="")
    alpaca_api_secret: str = Field(default="")
    alpaca_base_url: str = Field(default="https://paper-api.alpaca.markets")

    # Supabase private config
    supabase_url: str = Field(default="")
    supabase_service_role_key: str = Field(default="")
    supabase_jwt_secret: str = Field(default="")

    # Optional free-tier provider keys
    finnhub_api_key: str = Field(default="")
    alpha_vantage_api_key: str = Field(default="")
    fred_api_key: str = Field(default="")

    # Optional free-tier AI provider config
    ai_provider: Literal["none", "gemini", "groq", "ollama"] = Field(default="none")
    gemini_api_key: str = Field(default="")
    groq_api_key: str = Field(default="")
    ollama_base_url: str = Field(default="http://127.0.0.1:11434")
    ollama_model: str = Field(default="llama3.1:8b")

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def trusted_host_list(self) -> list[str]:
        return [h.strip() for h in self.trusted_hosts.split(",") if h.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
