"""Typed payloads of the Core Platform API (/platform/v1) that this product uses."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class OrgRef(BaseModel):
    id: str
    name: str
    role: str | None = None


class PlatformUser(BaseModel):
    id: str
    name: str
    email: str | None = None
    phone: str | None = None  # verified mobile in E.164 (identity), used for same-mobile checks
    avatar_url: str | None = None
    locale: Literal["fa", "en"] = "fa"
    orgs: list[OrgRef] = Field(default_factory=list)


class OrgMember(BaseModel):
    user_id: str
    name: str
    role: str
    department: str | None = None
    email: str | None = None
    title: str | None = None
    avatar_url: str | None = None


class OtpChallenge(BaseModel):
    id: str
    expires_at: datetime
    destination_masked: str


class StoredFile(BaseModel):
    """A file handed to Core ``files``: scanned for viruses before anything else may read it."""

    file_id: str
    scan: Literal["clean", "infected", "pending"] = "pending"


class WebhookSubscription(BaseModel):
    id: str
    url: str
    events: list[str]
    active: bool = True
    created_at: datetime


class WebhookDelivery(BaseModel):
    id: str
    event_type: str
    status: Literal["delivered", "failed", "retrying"]
    attempts: int
    last_status_code: int | None = None
    at: datetime


class Upload(BaseModel):
    file_id: str
    upload_url: str
    expires_at: datetime


class Recipient(BaseModel):
    """A Resana user, or a contact without an account (candidate, referee); Core never stores it."""

    user_id: str | None = None
    phone: str | None = None
    email: str | None = None
    locale: Literal["fa", "en"] = "fa"


type Channel = Literal["in_app", "push", "email", "sms", "telegram", "bale"]


def _in_app() -> list[Channel]:
    return ["in_app"]


class Notification(BaseModel):
    recipient: Recipient
    template: str  # e.g. "pazira.thing_created"
    data: dict[str, Any] = Field(default_factory=dict)
    channels: list[Channel] = Field(default_factory=_in_app)
    org_id: str | None = None
    respect_quiet_hours: bool = True
    idempotency_key: str | None = None


class Entitlements(BaseModel):
    plan: str
    limits: dict[str, int] = Field(default_factory=dict)  # -1 = unlimited
    features: list[str] = Field(default_factory=list)
    usage: dict[str, int] = Field(default_factory=dict)  # this billing period, by unit

    def limit(self, key: str) -> int:
        return self.limits.get(key, 0)

    def has(self, feature: str) -> bool:
        return feature in self.features


PolicyDecision = Literal["allow", "approval", "deny"]
