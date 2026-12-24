"""Bot updates for products: what a Telegram or Bale bot a product connected through Core receives.

A product that declares ``messenger.hook_url`` in its manifest takes the updates of the bots it
connects (``POST /platform/v1/connections``). Core gets them one of two ways, per provider
(``CORE_MESSENGER_UPDATES``):

- **webhook**: when the connection is created Core calls ``setWebhook`` with
  ``{CORE_PUBLIC_URL}/webhooks/messengers/{connection_id}`` and a random ``secret_token``. Telegram
  sends the token back in ``X-Telegram-Bot-Api-Secret-Token``; Core keeps only its SHA-256 and
  answers 401 to anything else. This needs an https public URL, so without one Core polls.
- **poll**: the scheduler's ``messenger_poll`` job long-polls ``getUpdates`` from the connection's
  offset (one leader, so one poller per bot).

Each update is stored once per ``(connection_id, update_id)`` in ``messenger_updates``, Core's
outbox for bot updates, in the transaction that records ``core.messenger.update_received``. The
worker posts it to the product's hook at least once, signed with a Core JWT (``aud`` = the
product, header ``typ`` = ``resana-hook+jwt``, ``body_sha256`` = the body's digest). A failed post
retries on the webhook backoff; after the last attempt, after ``CORE_WEBHOOK_MAX_AGE_HOURS``, or
when the product has no hook or is no longer installed, the update is dead-lettered (``status:
dead``) and ``core.messenger.update_dead_lettered`` goes out. A delivered update's payload is
cleared; delivered and dead rows are deleted after ``CORE_MESSENGER_UPDATE_RETENTION_DAYS``.

``setWebhook``, ``deleteWebhook`` and ``getUpdates`` against the live Telegram and Bale APIs need a
real bot token; the test suite has none, so only their refusal of a revoked token is exercised.
"""

import asyncio
import hashlib
import hmac
import json
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import httpx
import structlog
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from resana_core import outbox
from resana_core.errors import ProblemError, invalid
from resana_core.kit.ids import new_id
from resana_core.models import Connection, MessengerUpdate, Product
from resana_core.providers.messengers import BotApi, MessengerError
from resana_core.runtime import Runtime
from resana_core.services import connectors, installs
from resana_core.services.webhooks import BACKOFF
from resana_core.settings import Settings

log = structlog.get_logger(__name__)

SECRET_HEADER = "X-Telegram-Bot-Api-Secret-Token"  # noqa: S105 (a header name)
PROVIDERS = ("telegram", "bale")
HOOK_TOKEN_TYPE = "resana-hook+jwt"  # noqa: S105 (a JWT header type)
PURPOSE = "messenger.update"
CORE_ACTOR = "resana-core"
MAX_BODY = 1024 * 1024
MAX_UPDATE_ID = 2**63 - 1

Mode = Literal["webhook", "poll"]


def _digest(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def hook_url(product: Product | None) -> str | None:
    """The product's bot hook (``messenger.hook_url`` in its manifest), if it declares one."""
    spec = ((product.manifest or {}).get("messenger") or {}) if product else {}
    url = spec.get("hook_url")
    return str(url) if url else None


def mode(settings: Settings, provider: str) -> Mode:
    wanted = settings.messenger_updates.get(provider, "webhook")
    if wanted == "webhook" and not settings.public_url.startswith("https://"):
        return "poll"  # Telegram calls only https URLs
    return wanted


def callback_url(settings: Settings, connection_id: str) -> str:
    return f"{settings.public_url.rstrip('/')}/webhooks/messengers/{connection_id}"


def prepare(connection: Connection, product: str, how: Mode) -> str:
    """Bind the connection's updates to ``product`` and return a new webhook secret (only its
    digest is kept). Anything the bot received before the binding stays with the provider."""
    secret = secrets.token_urlsafe(32)
    connection.config = {
        **connection.config,
        "updates": {"product": product, "mode": how, "secret_sha256": _digest(secret), "offset": 0},
    }
    return secret


def _bot(rt: Runtime, connection: Connection) -> BotApi:
    api = connectors.bot_api(rt, connection)
    if not isinstance(api, BotApi):
        raise ProblemError(409, "unsupported", f"{connection.provider} bots send no updates")
    return api


async def register(
    session: AsyncSession, rt: Runtime, connection: Connection, product: str
) -> bool:
    """When the connection is created: if ``product`` declares a bot hook, take the bot's updates
    for it (``setWebhook``, or ``deleteWebhook`` so that polling works). Returns whether it did."""
    if connection.provider not in PROVIDERS:
        return False
    if hook_url(await session.get(Product, product)) is None:
        return False
    how = mode(rt.settings, connection.provider)
    secret = prepare(connection, product, how)
    api = _bot(rt, connection)
    try:
        if how == "webhook":
            await api.set_webhook(callback_url(rt.settings, connection.id), secret_token=secret)
        else:
            await api.delete_webhook()
    except MessengerError as exc:
        raise ProblemError(
            422,
            f"connection_{exc.code}",
            f"{connection.provider} did not take the updates {how}: {exc}",
        ) from exc
    return True


async def unregister(rt: Runtime, connection: Connection) -> None:
    """Before a connection goes: stop the provider calling Core for it. Best effort; Core answers
    401 for a revoked connection anyway."""
    if (connection.config.get("updates") or {}).get("mode") != "webhook":
        return
    if not connection.secret_sealed or connection.provider not in PROVIDERS:
        return
    try:
        await _bot(rt, connection).delete_webhook()
    except MessengerError as exc:
        log.warning("messenger.unregister_failed", connection_id=connection.id, error=str(exc))


async def store(session: AsyncSession, connection: Connection, update: Any) -> bool:
    """Keep one update for the connection's product; False when it already has it."""
    update_id = update.get("update_id") if isinstance(update, dict) else None
    if not isinstance(update_id, int) or isinstance(update_id, bool):
        raise invalid("an update needs an integer update_id", field="update_id")
    if not 0 <= update_id <= MAX_UPDATE_ID:
        raise invalid("update_id is out of range", field="update_id")
    assert isinstance(update, dict)  # noqa: S101 (narrowed above)
    product = str((connection.config.get("updates") or {}).get("product") or "")
    now = datetime.now(UTC)
    row_id = new_id("mupd")
    stored = await session.scalar(
        insert(MessengerUpdate)
        .values(
            id=row_id,
            connection_id=connection.id,
            org_id=connection.org_id,
            product=product,
            provider=connection.provider,
            update_id=update_id,
            payload=update,
            status="pending",
            attempts=0,
            created_at=now,
            next_attempt_at=now,
        )
        .on_conflict_do_nothing(index_elements=["connection_id", "update_id"])
        .returning(MessengerUpdate.id)
    )
    if stored is None:
        return False
    await outbox.emit(
        session,
        "core.messenger.update_received",
        key=connection.id,
        org_id=connection.org_id,
        data={
            "delivery_id": row_id,
            "connection_id": connection.id,
            "provider": connection.provider,
            "product": product,
            "update_id": update_id,
        },
    )
    await session.execute(text("SELECT pg_notify('platform_messenger', :id)"), {"id": row_id})
    return True


async def authenticate(session: AsyncSession, connection_id: str, secret: str | None) -> Connection:
    """The live connection a webhook request is for, by its secret token; 401 otherwise (an
    unknown or revoked connection answers the same as a wrong secret)."""
    connection = await session.get(Connection, connection_id)
    expected = ""
    if connection is not None and connection.revoked_at is None:
        expected = str((connection.config.get("updates") or {}).get("secret_sha256") or "")
    if not expected or not secret or not hmac.compare_digest(_digest(secret), expected):
        raise ProblemError(401, "invalid_secret_token", "the secret token does not match")
    assert connection is not None  # noqa: S101 (an expected digest means a live connection)
    return connection


async def receive(session: AsyncSession, connection: Connection, body: bytes) -> bool:
    """One webhook request's update, stored for the connection's product."""
    if len(body) > MAX_BODY:
        raise ProblemError(413, "too_large", "the update is too large")
    try:
        update = json.loads(body)
    except ValueError as exc:
        raise invalid("the update is not JSON") from exc
    return await store(session, connection, update)


async def _dead(session: AsyncSession, row: MessengerUpdate, reason: str) -> None:
    row.status = "dead"
    row.next_attempt_at = None
    row.error = row.error or reason
    await outbox.emit(
        session,
        "core.messenger.update_dead_lettered",
        key=row.connection_id,
        org_id=row.org_id,
        data={
            "delivery_id": row.id,
            "connection_id": row.connection_id,
            "provider": row.provider,
            "product": row.product,
            "update_id": row.update_id,
            "attempts": row.attempts,
            "reason": reason,
        },
    )


def _body(row: MessengerUpdate) -> bytes:
    delivery = {
        "id": row.id,
        "connection_id": row.connection_id,
        "org_id": row.org_id,
        "provider": row.provider,
        "update_id": row.update_id,
        "update": row.payload,
    }
    return json.dumps(delivery, ensure_ascii=False, separators=(",", ":")).encode()


async def _post(rt: Runtime, session: AsyncSession, row: MessengerUpdate, url: str) -> None:
    body = _body(row)
    claims = {
        "sub": CORE_ACTOR,
        "aud": row.product,
        "client_id": CORE_ACTOR,
        "token_type": "messenger_update",
        "purpose": PURPOSE,
        "org_id": row.org_id,
        "connection_id": row.connection_id,
        "update_id": row.update_id,
        "delivery_id": row.id,
        "body_sha256": hashlib.sha256(body).hexdigest(),
        "jti": new_id("rt"),
    }
    token = await rt.keys.sign(claims, rt.settings.messenger_hook_token_ttl, typ=HOOK_TOKEN_TYPE)
    row.attempts += 1
    try:
        res = await rt.http.post(
            url,
            content=body,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {token}",
                "User-Agent": "Resana-Messenger/1",
                "Resana-Delivery": row.id,
                "Resana-Update-Id": str(row.update_id),
            },
            timeout=rt.settings.webhook_timeout_seconds,
            follow_redirects=False,
        )
        row.response_status = res.status_code
        ok = 200 <= res.status_code < 300
        row.error = None if ok else f"HTTP {res.status_code}"
    except httpx.HTTPError as exc:
        ok = False
        row.response_status = None
        row.error = str(exc)[:500] or exc.__class__.__name__
    now = datetime.now(UTC)
    if ok:
        row.status = "delivered"
        row.delivered_at = now
        row.next_attempt_at = None
        row.payload = {}
        return
    too_old = now - row.created_at > timedelta(hours=rt.settings.webhook_max_age_hours)
    if row.attempts > len(BACKOFF) or too_old:
        await _dead(session, row, "delivery_failed")
        return
    row.status = "retrying"
    row.next_attempt_at = now + timedelta(seconds=BACKOFF[row.attempts - 1])
    log.warning(
        "messenger.delivery_failed",
        delivery_id=row.id,
        product=row.product,
        attempts=row.attempts,
        error=row.error,
        next_attempt_at=row.next_attempt_at.isoformat(),
    )


async def dispatch_due(rt: Runtime, *, limit: int = 20) -> int:
    """The worker's loop: post due updates to their products' hooks."""
    now = datetime.now(UTC)
    async with rt.sessionmaker() as session, session.begin():
        due = (
            await session.scalars(
                select(MessengerUpdate)
                .where(
                    MessengerUpdate.status.in_(("pending", "retrying")),
                    MessengerUpdate.next_attempt_at <= now,
                )
                .order_by(MessengerUpdate.next_attempt_at, MessengerUpdate.update_id)
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
        ).all()
        hooks: dict[str, str | None] = {}
        for row in due:
            if row.product not in hooks:
                hooks[row.product] = hook_url(await session.get(Product, row.product))
            url = hooks[row.product]
            if url is None:
                await _dead(session, row, "no_hook")
            elif not await installs.installed(session, row.org_id, row.product):
                await _dead(session, row, "product_not_installed")
            else:
                await _post(rt, session, row, url)
        return len(due)


async def _poll_one(rt: Runtime, connection_id: str) -> int:
    async with rt.sessionmaker() as session:
        connection = await session.get(Connection, connection_id)
        if connection is None or connection.revoked_at is not None:
            return 0
        updates = dict(connection.config.get("updates") or {})
    try:
        batch = await _bot(rt, connection).get_updates(
            int(updates.get("offset") or 0), hold=rt.settings.messenger_poll_timeout_seconds
        )
    except MessengerError as exc:
        log.warning("messenger.poll_failed", connection_id=connection_id, error=str(exc))
        await connectors.mark_broken(rt, connection, exc, str(updates.get("product") or ""))
        return 0
    if not batch:
        return 0
    taken = 0
    async with rt.sessionmaker() as session, session.begin():
        connection = await session.get(Connection, connection_id, with_for_update=True)
        if connection is None:
            return 0
        offset = int((connection.config.get("updates") or {}).get("offset") or 0)
        for update in batch:
            update_id = update.get("update_id")
            if not isinstance(update_id, int) or isinstance(update_id, bool):
                continue
            taken += int(await store(session, connection, update))
            offset = max(offset, update_id + 1)
        # the next getUpdates with this offset confirms these to the provider
        current = dict(connection.config.get("updates") or {})
        connection.config = {**connection.config, "updates": {**current, "offset": offset}}
    return taken


async def poll(rt: Runtime) -> int:
    """The scheduler's ``messenger_poll`` job: one long-poll pass over every polling bot."""
    async with rt.sessionmaker() as session:
        ids = (
            await session.scalars(
                select(Connection.id).where(
                    Connection.revoked_at.is_(None),
                    Connection.status == "active",
                    Connection.provider.in_(PROVIDERS),
                    Connection.config["updates"]["mode"].astext == "poll",
                )
            )
        ).all()
    if not ids:
        return 0
    gate = asyncio.Semaphore(rt.settings.messenger_poll_concurrency)

    async def one(connection_id: str) -> int:
        async with gate:
            try:
                return await _poll_one(rt, connection_id)
            except Exception:
                log.exception("messenger.poll_error", connection_id=connection_id)
                return 0

    return sum(await asyncio.gather(*(one(i) for i in ids)))
