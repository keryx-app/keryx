"""Database configuration using Pydantic Settings."""

from functools import lru_cache
from urllib.parse import quote_plus

from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseSettings(BaseSettings):
    """Database configuration settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    postgres_user: str = Field(..., description="PostgreSQL username")
    postgres_password: str = Field(..., description="PostgreSQL password")
    postgres_host: str = Field(default="localhost", description="PostgreSQL host")
    postgres_port: int = Field(default=5432, description="PostgreSQL port")
    postgres_db: str = Field(
        default="kerykes_db", description="PostgreSQL database name"
    )

    @computed_field
    @property
    def database_url(self) -> str:
        """Generate the database URL with URL-encoded password."""
        encoded_password = quote_plus(self.postgres_password)
        return f"postgresql+psycopg://{self.postgres_user}:{encoded_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"


@lru_cache
def get_settings() -> DatabaseSettings:
    """Get cached database settings instance."""
    return DatabaseSettings()


class AdminSettings(BaseSettings):
    """Admin authentication settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    admin_api_key: str = Field(
        ..., description="Static API key required for /admin endpoints"
    )


@lru_cache
def get_admin_settings() -> AdminSettings:
    """Get cached admin settings instance."""
    return AdminSettings()


class AuthSettings(BaseSettings):
    """Authentication settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    cookie_secure: bool = Field(
        default=True,
        description="Whether the auth cookie requires HTTPS; disable for e2e tests",
    )
    token_secret: str = Field(
        ...,
        description=(
            "Secret used to sign/verify fastapi-users' password-reset and "
            "email-verification JWTs (UserManager.reset_password_token_secret "
            "/ verification_token_secret)"
        ),
    )


@lru_cache
def get_auth_settings() -> AuthSettings:
    """Get cached auth settings instance."""
    return AuthSettings()


class EmailSettings(BaseSettings):
    """Outgoing transactional email settings (Resend)."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    resend_api_key: str = Field(..., description="API key for the Resend email API")
    email_from_address: str = Field(
        default="Keryx <noreply@keryx.app>",
        description="From address used for outgoing transactional emails",
    )
    frontend_url: str = Field(
        default="http://localhost",
        description=(
            "Base URL of the frontend, used to build links in outgoing "
            "emails (e.g. the password-reset link)"
        ),
    )
    admin_notification_email: str | None = Field(
        default=None,
        description=(
            "Address that gets a notification email whenever someone "
            "creates an account. Unset means no notifications are sent"
        ),
    )


@lru_cache
def get_email_settings() -> EmailSettings:
    """Get cached email settings instance."""
    return EmailSettings()


class AppSettings(BaseSettings):
    """General application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    enable_docs: bool = Field(
        default=True,
        description="Whether to expose /docs, /redoc and /openapi.json",
    )
    enable_test_endpoints: bool = Field(
        default=False,
        description=(
            "Whether to mount /testing/*, test-only endpoints that let e2e "
            "reach states (e.g. a valid email-verification token) it has no "
            "real inbox to obtain otherwise. Never enabled outside e2e/dev."
        ),
    )


@lru_cache
def get_app_settings() -> AppSettings:
    """Get cached app settings instance."""
    return AppSettings()


class AnthropicSettings(BaseSettings):
    """Anthropic API configuration settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    anthropic_api_key: str = Field(
        ..., description="API key used to call the Anthropic (Claude) API"
    )


@lru_cache
def get_anthropic_settings() -> AnthropicSettings:
    """Get cached Anthropic settings instance."""
    return AnthropicSettings()


class ChatSettings(BaseSettings):
    """Limits on story chat (KER-303)."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    chat_daily_messages: int = Field(
        default=30,
        description="Questions a reader may ask in story chat per UTC day",
    )
    chat_max_turns: int = Field(
        default=10,
        description="Questions one story chat conversation may hold",
    )
    chat_max_tool_calls: int = Field(
        default=2,
        description="Articles story chat may read in full for one answer",
    )


@lru_cache
def get_chat_settings() -> ChatSettings:
    """Get cached chat settings instance."""
    return ChatSettings()


class VoyageSettings(BaseSettings):
    """Voyage AI embeddings configuration settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    voyage_api_key: str = Field(
        ..., description="API key used to call the Voyage AI embeddings API"
    )


@lru_cache
def get_voyage_settings() -> VoyageSettings:
    """Get cached Voyage settings instance."""
    return VoyageSettings()


class InngestSettings(BaseSettings):
    """Inngest orchestration configuration settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    inngest_app_id: str = Field(
        default="keryx",
        description=(
            "Inngest app ID; changing it makes Inngest think this is a different app"
        ),
    )
    inngest_event_key: str | None = Field(
        default=None,
        description="Inngest event key;",
    )
    inngest_signing_key: str | None = Field(
        default=None,
        description="Inngest signing key;",
    )
    inngest_dev_server_url: str | None = Field(
        default=None,
        description=(
            "Base URL for a locally-running Inngest Dev Server (e.g. "
            "http://inngest:8288 inside docker-compose, where the SDK's "
            "http://127.0.0.1:8288 dev-mode default doesn't resolve since "
            "the Dev Server runs in its own container). Only used when "
            "INNGEST_SIGNING_KEY is unset."
        ),
    )


@lru_cache
def get_inngest_settings() -> InngestSettings:
    """Get cached Inngest settings instance."""
    return InngestSettings()


class PubsubSettings(BaseSettings):
    """Pubsub configuration settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    redis_url: str = Field(..., description="Redis connection URL")


@lru_cache
def get_pubsub_settings() -> PubsubSettings:
    """Get cached pubsub settings instance."""
    return PubsubSettings()
