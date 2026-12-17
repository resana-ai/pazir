"""Short-lived signed links to files in Pazira's vault (``GET /v1/files/{token}``).

A link names one object, its tenant, how to serve it and who it was issued to; it is signed with
the service secret and lives 60 seconds by default (product doc §3: document links are 60 s,
export links 15 minutes). The web and portal apps proxy these links so files never sit in a
browser cache (``Cache-Control: no-store``).
"""

import base64
import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from pazira_api.errors import Problem
from pazira_common.crypto import derive_key


@dataclass(frozen=True)
class FileLink:
    tenant_id: str
    key: str
    content_type: str
    filename: str
    issued_to: str
    expires_at: datetime
    disposition: str = "inline"  # inline (viewer) | attachment (download)
    watermark: str | None = None


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def sign(secret: bytes, link: FileLink) -> str:
    payload = json.dumps(
        {
            "t": link.tenant_id,
            "k": link.key,
            "c": link.content_type,
            "f": link.filename,
            "u": link.issued_to,
            "e": int(link.expires_at.timestamp()),
            "d": link.disposition,
            "w": link.watermark,
        },
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode()
    mac = hmac.new(derive_key(secret, "file-link"), payload, hashlib.sha256).digest()
    return f"{_b64(payload)}.{_b64(mac)}"


def _payload(secret: bytes, token: str) -> dict[str, Any] | None:
    try:
        body, mac = token.split(".", 1)
        payload = _unb64(body)
        expected = hmac.new(derive_key(secret, "file-link"), payload, hashlib.sha256).digest()
        if not hmac.compare_digest(expected, _unb64(mac)):
            return None
        data: dict[str, Any] = json.loads(payload)
    except ValueError:
        return None
    return data


def verify(secret: bytes, token: str, now: datetime) -> FileLink:
    data = _payload(secret, token)
    if data is None:
        raise Problem(404, "not-found", "Not found")
    expires = datetime.fromtimestamp(int(data["e"]), now.tzinfo)
    if expires < now:
        raise Problem(410, "link-expired", "The link expired")
    return FileLink(
        tenant_id=str(data["t"]),
        key=str(data["k"]),
        content_type=str(data["c"]),
        filename=str(data["f"]),
        issued_to=str(data["u"]),
        expires_at=expires,
        disposition=str(data.get("d") or "inline"),
        watermark=data.get("w"),
    )


def issue(
    secret: bytes,
    public_url: str,
    *,
    tenant_id: str,
    key: str,
    content_type: str,
    filename: str,
    issued_to: str,
    now: datetime,
    seconds: int = 60,
    disposition: str = "inline",
    watermark: str | None = None,
) -> tuple[str, datetime]:
    expires = now + timedelta(seconds=seconds)
    token = sign(
        secret,
        FileLink(
            tenant_id, key, content_type, filename, issued_to, expires, disposition, watermark
        ),
    )
    return f"{public_url.rstrip('/')}/v1/files/{token}", expires
