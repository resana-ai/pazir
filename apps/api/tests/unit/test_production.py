"""A production start refuses missing, short and development secrets, and never prints them."""

from typing import Any

import pytest
from pydantic import ValidationError

from pazira_api.settings import Settings

GOOD: dict[str, Any] = {
    "env": "prod",
    "database_url": "postgresql+asyncpg://pazira_app:a-long-synthetic-word@db:5432/pazira",
    "redis_url": "redis://cache:6379/0",
    "kafka_bootstrap": "bus:9092",
    "oidc_issuer": "https://core.example.test",
    "oidc_jwks_url": "https://core.example.test/jwks",
    "platform_token_url": "http://core:8000/oauth/token",
    "platform_client_secret": "a-synthetic-service-value",
    "secret_key": "k" * 40,
}


def test_production_starts_with_its_own_values() -> None:
    assert Settings(**GOOD).env == "prod"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("platform_client_secret", ""),
        ("platform_client_secret", "short"),
        ("platform_client_secret", "pazira-api-dev-secret"),
        ("secret_key", "k" * 31),
        ("secret_key", "change-me-" * 5),
        ("database_url", "postgresql+asyncpg://pazira:pazira@db:5432/pazira"),
        ("database_url", "postgresql+asyncpg://pazira:postgres@db:5432/pazira"),
    ],
)
def test_production_refuses(field: str, value: str) -> None:
    with pytest.raises(ValidationError, match=field) as refused:
        Settings(**{**GOOD, field: value})
    assert GOOD["secret_key"] not in str(refused.value)
    assert GOOD["platform_client_secret"] not in str(refused.value)


def test_the_shared_environment_name_switches_the_guard_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    with pytest.raises(ValidationError, match="secret_key"):
        Settings(**{**GOOD, "env": "dev", "secret_key": "short"})
