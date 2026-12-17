from functools import lru_cache
from typing import Literal, Self

from pydantic import AnyHttpUrl, Field, PostgresDsn, RedisDsn, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from pazira_api.secrets import in_production, weak_database, weak_secret


class Settings(BaseSettings):
    """Every setting is an env var with the ``PAZIRA_`` prefix.

    The README "Configuration" table is generated from this class (``scripts/config_table.py``).
    """

    model_config = SettingsConfigDict(
        env_prefix="PAZIRA_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )

    env: Literal["dev", "test", "staging", "prod"] = "dev"  # stricter checks in staging and prod
    root_path: str = "/api"  # HTTPRoute rewrites /api → /
    public_url: AnyHttpUrl = AnyHttpUrl("https://pazira.resana.ai")  # links in messages and events
    database_url: PostgresDsn  # postgresql+asyncpg://…
    # of one process: (pool + overflow) x processes stays below the database's max_connections
    db_pool_size: int = Field(default=10, ge=1, le=100)
    db_max_overflow: int = Field(default=5, ge=0, le=100)
    # Legal reviewers required on a new contract template submission (1 or 2)
    template_approvals_required: int = Field(default=2, ge=1, le=2)
    redis_url: RedisDsn | None = None  # Valkey; idempotency keys, caches, short-lived state
    kafka_bootstrap: str | None = None  # None disables the outbox relay and consumers (local runs)
    oidc_issuer: AnyHttpUrl  # Resana identity ("Sign in with Resana")
    oidc_jwks_url: AnyHttpUrl  # signing keys of the identity provider
    oidc_audience: str = "pazira"  # expected `aud` of access tokens
    # Core Platform API
    platform_api_url: AnyHttpUrl = AnyHttpUrl("https://api.resana.ai/platform/v1")
    platform_token_url: AnyHttpUrl | None = None  # client-credentials token endpoint of identity
    platform_client_id: str = "pazira-api"  # service client of deploy/resana/product.yaml
    platform_client_secret: SecretStr = SecretStr("")  # from Vault
    platform_timeout_seconds: float = 5.0  # per call to Core
    # Core's document work takes seconds: a PDF rendered in a headless browser, a scan read by OCR
    platform_document_timeout_seconds: float = 30.0
    platform_ai_timeout_seconds: float = 60.0  # model calls through Core's AI layer
    vaght_api_url: AnyHttpUrl | None = None  # optional trusted Vaght API origin for agenda links
    calendar_invites: bool = False  # the first week as events in Core's calendar, with invitations
    # What only the previous Core (kadr_platform) offered, off unless a deployment still runs on it
    # (docs/adr/0019-features-that-need-the-previous-core.md)
    legacy_hire_events: bool = False  # drafts from kadr.*, niroo.* and fori.* hire events
    legacy_mailbox: bool = False  # welcome letter from the company's own mailbox
    legacy_companion: bool = False  # the browser overlay may read a new hire's form in full
    secret_key: SecretStr  # HMAC contact keys and field encryption (Vault in staging/prod)
    otel_endpoint: str | None = None  # OTLP/HTTP, e.g. http://otel-collector:4318
    log_level: str = "INFO"  # DEBUG, INFO, WARNING, ERROR
    cors_origins: list[str] = []  # browsers call the API through the web BFF, so usually empty
    # Host headers the MCP endpoint accepts (DNS-rebinding protection)
    mcp_allowed_hosts: list[str] = [
        "pazira.resana.ai",
        "pazira-api.pazira.svc",
        "pazira-api.pazira.svc:8000",
        "localhost",
        "localhost:8000",
        "api:8000",
        "test",
    ]
    authz_cache_seconds: int = 60  # cache of Core authorisation answers
    portal_url: AnyHttpUrl = AnyHttpUrl("https://pazira.resana.ai/welcome")  # new-hire portal
    web_url: AnyHttpUrl = AnyHttpUrl("https://pazira.resana.ai")  # HR panel (links in messages)
    # Pazira's own bucket for contracts and documents (object lock on signed PDFs)
    s3_endpoint: AnyHttpUrl | None = None  # MinIO or the in-country S3; None = AWS default
    s3_region: str = "ir-thr-1"
    s3_bucket: str = "pazira"
    s3_access_key: SecretStr = SecretStr("")  # from Vault
    s3_secret_key: SecretStr = SecretStr("")  # from Vault
    s3_object_lock: bool = True  # WORM retention for signed contracts (needs a lock-enabled bucket)
    file_link_seconds: int = 60  # lifetime of a document view link
    otp_ttl_seconds: int = 300  # signing code lifetime (5 minutes)
    otp_max_attempts: int = 5  # wrong codes before a challenge locks
    upload_max_bytes: int = 10 * 1024 * 1024  # per document
    upload_chunk_bytes: int = 1024 * 1024  # resumable upload chunk
    journeys_poll_seconds: float = 5.0  # how often the journeys worker looks for due timers

    @model_validator(mode="after")
    def _production_guards(self) -> Self:
        if in_production(self.env):
            if self.redis_url is None or self.kafka_bootstrap is None:
                raise ValueError("redis_url and kafka_bootstrap are required in staging and prod")
            if weak_database(str(self.database_url)):
                raise ValueError("database_url has a development password")
            if weak_secret(self.secret_key.get_secret_value(), 32):
                raise ValueError("secret_key must be a real secret of at least 32 characters")
            if not self.platform_token_url or not self.platform_client_id.strip():
                raise ValueError("platform_token_url and platform_client_id are required")
            if weak_secret(self.platform_client_secret.get_secret_value()):
                raise ValueError("platform_client_secret is missing, short or a development value")
            if not any(host.strip() for host in self.mcp_allowed_hosts):
                raise ValueError("mcp_allowed_hosts must include the Core gateway target")
        return self

    @property
    def secret_bytes(self) -> bytes:
        return self.secret_key.get_secret_value().encode()


@lru_cache
def get_settings() -> Settings:
    return Settings()  # values come from the environment
