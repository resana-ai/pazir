"""Tables every Resana product has: the transactional outbox and the consumer de-duplication log."""

from datetime import datetime

from sqlalchemy import Index, LargeBinary, String, Text, true
from sqlalchemy.orm import Mapped, mapped_column

from pazira_api.db import Base, TenantMixin, utcnow


class OutboxEvent(Base):
    """Written in the same transaction as the change; the relay publishes it (handbook §6.7)."""

    __tablename__ = "outbox"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # CloudEvents id (evt_…)
    topic: Mapped[str] = mapped_column(String(120))  # e.g. pazira.thing or core.audit.ingest
    key: Mapped[str] = mapped_column(String(80))  # partition key = entity id
    payload: Mapped[bytes] = mapped_column(LargeBinary)  # structured CloudEvent JSON, ids only
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    published_at: Mapped[datetime | None] = mapped_column(default=None)
    # set aside (``events.aside``): "deletion" (about a person's data) or "entry"
    refused: Mapped[str | None] = mapped_column(String(20), default=None)

    __table_args__ = (
        Index("ix_outbox_unpublished", "created_at", postgresql_where="published_at IS NULL"),
        Index("ix_outbox_refused", "refused", postgresql_where="refused IS NOT NULL"),
    )


class ProcessedEvent(Base):
    """``INSERT … ON CONFLICT DO NOTHING`` makes every consumer idempotent."""

    __tablename__ = "processed_events"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    consumer: Mapped[str] = mapped_column(String(80), primary_key=True)
    processed_at: Mapped[datetime] = mapped_column(default=utcnow)


class HttpReceipt(TenantMixin, Base):
    """An encrypted response with no stored token, raw key or raw request body."""

    __tablename__ = "http_receipts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    request_hash: Mapped[str] = mapped_column(String(64))
    authority: Mapped[str] = mapped_column(String(64))
    payload: Mapped[str | None] = mapped_column(Text)
    erase_with_hires: Mapped[bool] = mapped_column(server_default=true())
    expires_at: Mapped[datetime] = mapped_column(index=True)
