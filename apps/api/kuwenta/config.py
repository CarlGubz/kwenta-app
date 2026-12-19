from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All configuration comes from environment variables (or a .env file)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Core
    database_url: str = "sqlite:///./kuwenta.db"
    auth_secret: str = "change-me-in-production"
    auth_token_minutes: int = 60 * 12
    cors_origins: str = "http://localhost:3000"
    public_base_url: str = "http://localhost:8000"

    # Storage: "local" writes to ./data/uploads, "azure" uses Blob Storage
    storage_backend: str = "local"
    local_storage_dir: str = "./data/uploads"
    blob_connection_string: str = ""
    blob_container: str = "documents"

    # Azure AI Document Intelligence (OCR). Empty = local fallback.
    docintel_endpoint: str = ""
    docintel_key: str = ""

    # Azure OpenAI (structuring + categorization). Empty = rule-based fallback.
    aoai_endpoint: str = ""
    aoai_key: str = ""
    aoai_deployment: str = ""
    aoai_api_version: str = "2024-10-21"

    # Messenger
    messenger_verify_token: str = ""
    messenger_page_token: str = ""
    messenger_app_secret: str = ""

    # Pipeline
    confidence_auto_flag: float = 0.85
    worker_poll_seconds: float = 2.0
    max_upload_mb: int = 15

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def ocr_enabled(self) -> bool:
        return bool(self.docintel_endpoint and self.docintel_key)

    @property
    def llm_enabled(self) -> bool:
        return bool(self.aoai_endpoint and self.aoai_key and self.aoai_deployment)


@lru_cache
def get_settings() -> Settings:
    return Settings()
