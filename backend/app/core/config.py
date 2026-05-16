from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "local"
    database_url: str = "postgresql+asyncpg://warroom:warroom@localhost:5432/warroom"
    default_merchant_id: str = "demo-merchant"

    google_application_credentials: str | None = Field(default=None, alias="GOOGLE_APPLICATION_CREDENTIALS")
    gemini_project_id: str | None = None
    gemini_location: str = "us-central1"
    gemini_model: str = "google/gemini-2.5-flash"

    shopify_shop_domain: str | None = None
    shopify_admin_token: str | None = None
    shopify_api_version: str = "2026-01"

    meta_access_token: str | None = None
    meta_ad_account_id: str | None = None
    meta_api_version: str = "v23.0"

    zendesk_subdomain: str | None = None
    zendesk_email: str | None = None
    zendesk_api_token: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()

