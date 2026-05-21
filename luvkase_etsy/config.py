"""Application settings loaded from environment variables."""

from functools import lru_cache

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration; never commit real secrets — use `.env` locally."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    etsy_client_id: str = Field(
        ...,
        validation_alias=AliasChoices("ETSY_CLIENT_ID", "etsy_client_id"),
        description="Etsy App API Key keystring (client_id in OAuth terms).",
    )
    etsy_client_secret: str | None = Field(
        default=None,
        validation_alias=AliasChoices("ETSY_CLIENT_SECRET", "etsy_client_secret"),
        description="Optional shared secret from the Etsy app dashboard.",
    )
    etsy_redirect_uri: str = Field(
        ...,
        validation_alias=AliasChoices("ETSY_REDIRECT_URI", "etsy_redirect_uri"),
        description="Registered HTTPS redirect URI (must match Etsy app settings exactly).",
    )
    etsy_scopes: str = Field(
        default="listings_r shops_r listings_w transactions_r transactions_w",
        validation_alias=AliasChoices("ETSY_SCOPES", "etsy_scopes"),
        description="Space-separated OAuth scopes.",
    )

    database_url: str = Field(
        default="sqlite:///./data/luvkase_etsy.db",
        validation_alias=AliasChoices("DATABASE_URL", "database_url"),
    )

    etsy_authorize_url: str = "https://www.etsy.com/oauth/connect"
    etsy_token_url: str = "https://api.etsy.com/v3/public/oauth/token"
    etsy_api_base: str = "https://openapi.etsy.com/v3/application"

    @field_validator("etsy_redirect_uri")
    @classmethod
    def redirect_must_be_https(cls, v: str) -> str:
        if not v.lower().startswith("https://"):
            raise ValueError(
                "ETSY_REDIRECT_URI must use https:// (Etsy rejects http callbacks)."
            )
        return v

    def scope_list(self) -> list[str]:
        return [s for s in self.etsy_scopes.replace(",", " ").split() if s]


@lru_cache
def get_settings() -> Settings:
    return Settings()
