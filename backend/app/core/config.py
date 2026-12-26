"""Validated settings; deployment variables override the backend-local .env file."""

from pathlib import Path
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="forbid",
        hide_input_in_errors=True,
    )

    env: Literal["development", "test", "production"] = "development"
    app_name: str = Field(default="Twiggy Genie", min_length=1, max_length=80)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    port: int = Field(default=8000, ge=1, le=65535)
    api_docs_enabled: bool = False
    trusted_hosts: list[str] = Field(default_factory=lambda: ["localhost", "127.0.0.1"])
    cors_origins: list[str] = Field(default_factory=list)
    public_base_url: str = "http://localhost:8000"
    max_request_body_bytes: int = Field(default=1048576, ge=1024, le=10485760)

    mongodb_uri: SecretStr = SecretStr("")
    mongodb_db: str = Field(default="twiggy", pattern=r"^[A-Za-z0-9_-]{1,63}$")
    mongodb_timeout_ms: int = Field(default=5000, ge=100, le=30000)
    mongodb_max_pool_size: int = Field(default=10, ge=1, le=100)
    jwt_secret: SecretStr
    access_token_ttl_seconds: int = Field(default=900, ge=60, le=3600)
    refresh_token_ttl_days: int = Field(default=30, ge=1, le=90)
    mcp_token_ttl_days: int = Field(default=30, ge=1, le=365)
    auth_rate_limit: int = Field(default=20, ge=1)
    eval_rate_limit: int = Field(default=120, ge=1)
    rate_limit_window_seconds: int = Field(default=60, ge=1, le=3600)
    password_hash_concurrency: int = Field(default=2, ge=1, le=4)

    mcp_allowed_hosts: list[str] = Field(default_factory=list)
    mcp_allowed_origins: list[str] = Field(default_factory=list)
    oauth_clients: dict[str, list[str]] = Field(default_factory=dict)
    oauth_consent_url: str = ""
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = ""
    gemini_lite_model: str = ""
    groq_api_key: SecretStr = SecretStr("")
    groq_model: str = ""
    groq_stt_model: str = ""
    voice_rate_limit: int = Field(default=6, ge=1)
    group_max_members: int = Field(default=10, ge=2, le=50)
    group_max_portions: int = Field(default=50, ge=1, le=500)
    group_ttl_minutes: int = Field(default=120, ge=1, le=120)
    chat_rate_limit: int = Field(default=30, ge=1)
    chat_turn_timeout_seconds: int = Field(default=75, ge=10, le=180)
    chat_max_tools: int = Field(default=8, ge=3, le=8)
    chat_history_limit: int = Field(default=40, ge=2, le=100)
    llm_timeout_seconds: int = Field(default=15, ge=1, le=60)
    llm_cooldown_seconds: int = Field(default=60, ge=1, le=3600)
    llm_usage_ttl_days: int = Field(default=7, ge=1, le=90)

    high_value_threshold: int = Field(default=2000, gt=0)
    confirmation_ttl_seconds: int = Field(default=300, ge=30, le=3600)
    max_cart_lines: int = Field(default=25, ge=1, le=100)
    max_cart_item_quantity: int = Field(default=50, ge=1, le=1000)
    audit_event_ttl_days: int = Field(default=7, ge=1, le=90)
    avg_speed_kmph: float = Field(default=22, gt=0, le=200, allow_inf_nan=False)
    road_factor: float = Field(default=1.3, ge=1, le=10, allow_inf_nan=False)
    enforce_open_hours: bool = False
    sim_time_scale: float = Field(default=1, gt=0, le=1000, allow_inf_nan=False)
    delivery_fee: int = Field(default=0, ge=0)
    tax_percent: float = Field(default=0, ge=0, le=100, allow_inf_nan=False)
    eval_endpoint_enabled: bool = True
    eval_token_ttl_hours: int = Field(default=168, ge=1, le=168)

    @field_validator("jwt_secret")
    @classmethod
    def validate_jwt_secret(cls, value: SecretStr) -> SecretStr:
        secret = value.get_secret_value()
        if len(secret.encode("utf-8")) < 32 or len(set(secret)) < 12:
            raise ValueError("JWT_SECRET must be a randomly generated secret of at least 32 bytes")
        return value

    @field_validator("mongodb_uri")
    @classmethod
    def validate_mongodb_uri(cls, value: SecretStr) -> SecretStr:
        uri = value.get_secret_value()
        if uri and not uri.startswith(("mongodb://", "mongodb+srv://")):
            raise ValueError("MONGODB_URI must use mongodb:// or mongodb+srv://")
        return value

    @field_validator("trusted_hosts", "mcp_allowed_hosts")
    @classmethod
    def validate_hosts(cls, values: list[str]) -> list[str]:
        if any(not v or v == "*" or "/" in v or any(c.isspace() for c in v) for v in values):
            raise ValueError("Host allowlists require explicit hostnames, not URLs or wildcard '*'")
        return values

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, values: list[str]) -> list[str]:
        if values == ["*"]:
            return values
        return cls.validate_origins(values)

    @field_validator("mcp_allowed_origins")
    @classmethod
    def validate_origins(cls, values: list[str]) -> list[str]:
        for value in values:
            parsed = urlsplit(value)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or "*" in value
                or parsed.username
                or parsed.password
                or parsed.path
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError("Origins must be explicit http(s) origins without paths")
        return values

    @field_validator("public_base_url")
    @classmethod
    def validate_public_url(cls, value: str) -> str:
        cls.validate_origins([value])
        return value

    @model_validator(mode="after")
    def validate_production(self) -> Self:
        if bool(self.oauth_clients) != bool(self.oauth_consent_url):
            raise ValueError("Configure OAUTH_CLIENTS and OAUTH_CONSENT_URL together.")
        if self.oauth_consent_url:
            consent = urlsplit(self.oauth_consent_url)
            origin = f"{consent.scheme}://{consent.netloc}"
            if origin not in self.cors_origins or consent.query or consent.fragment:
                raise ValueError("The consent page must use an explicit frontend origin.")
            for client_id, redirects in self.oauth_clients.items():
                if not client_id.strip() or len(client_id) > 120 or not redirects:
                    raise ValueError("Each OAuth client requires an ID and callback.")
                for redirect in redirects:
                    callback = urlsplit(redirect)
                    local = callback.hostname in {"localhost", "127.0.0.1", "::1"}
                    if (
                        not callback.hostname
                        or callback.fragment
                        or callback.username
                        or callback.password
                        or callback.query
                        or callback.scheme != "https"
                        and not (local and callback.scheme == "http")
                    ):
                        raise ValueError("Use an HTTPS callback or a local loopback callback.")
        if not self.trusted_hosts:
            raise ValueError("TRUSTED_HOSTS must contain at least one hostname")
        if self.cors_origins == ["*"] and self.env != "development":
            raise ValueError("CORS_ORIGINS=['*'] is only allowed in development")
        if self.env == "production":
            if not self.mongodb_uri.get_secret_value():
                raise ValueError("MONGODB_URI is required in production")
            if not self.public_base_url.startswith("https://"):
                raise ValueError("PUBLIC_BASE_URL must use HTTPS in production")
            if any(not origin.startswith("https://") for origin in self.cors_origins):
                raise ValueError("Production CORS origins must use HTTPS")
            hostname = urlsplit(self.public_base_url).hostname
            if hostname not in self.trusted_hosts:
                raise ValueError("TRUSTED_HOSTS must include the public API hostname")
        return self
