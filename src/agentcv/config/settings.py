from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    log_level: str = "INFO"
    dry_run: bool = True
    auto_apply_enabled: bool = False
    match_threshold: float = Field(default=0.80, ge=0.0, le=1.0)
    daily_apply_quota: int = Field(default=20, ge=1)
    fast_mode: bool = True
    max_offers_to_process: int = Field(default=3, ge=1, le=50)
    skip_llm: bool = True

    database_url: str = "postgresql+asyncpg://agentcv:agentcv@localhost:5432/agentcv"
    redis_url: str = "redis://localhost:6379/0"

    # LLM: openai | grok (xAI, OpenAI-compatible)
    llm_provider: str = "openai"
    llm_api_key: str = ""
    llm_base_url: str = ""
    llm_model: str = ""

    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_embedding_model: str = "text-embedding-3-small"

    @property
    def resolved_llm_api_key(self) -> str:
        return self.llm_api_key or self.openai_api_key

    @property
    def resolved_llm_model(self) -> str:
        if self.llm_model:
            return self.llm_model
        provider = self.llm_provider.lower()
        if provider in {"grok", "xai"}:
            return "grok-3-mini"
        if provider == "groq":
            return "llama-3.3-70b-versatile"
        return self.openai_model

    @property
    def resolved_llm_base_url(self) -> str | None:
        if self.llm_base_url:
            return self.llm_base_url
        provider = self.llm_provider.lower()
        if provider in {"grok", "xai"}:
            return "https://api.x.ai/v1"
        if provider == "groq":
            return "https://api.groq.com/openai/v1"
        return None

    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "candidature@example.com"
    smtp_tls: bool = False
    smtp_reply_to: str = ""
    smtp_bcc: str = ""

    imap_host: str = "localhost"
    imap_port: int = 1143
    imap_user: str = ""
    imap_password: str = ""
    imap_ssl: bool = False

    n8n_webhook_secret: str = "change-me-n8n-secret"
    n8n_base_url: str = "http://localhost:5678"

    profile_path: Path = Path("data/profile/profile.yaml")
    cv_path: Path = Path("data/profile/cv.md")
    output_dir: Path = Path("data/output")

    linkedin_email: str = ""
    linkedin_password: str = ""
    indeed_api_key: str = ""
    glassdoor_api_key: str = ""
    wellfound_api_key: str = ""

    default_query: str = (
        "data scientist OR data engineer OR data analyst OR big data internship"
    )

    default_locations: str = (
        "Morocco,France,Belgium,Switzerland,Canada,Germany,Spain,United Kingdom,United States"
    )

    @property
    def location_list(self) -> list[str]:
        return [loc.strip() for loc in self.default_locations.split(",") if loc.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
