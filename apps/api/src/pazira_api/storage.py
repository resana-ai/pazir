"""Pazira's own object storage for contracts, letters, documents and exports.

Every object is encrypted by the application with a key derived per tenant (AES-256-GCM, the
tenant id bound as associated data) before it reaches S3, so a leaked bucket reveals nothing.
Signed contract PDFs are written with S3 Object Lock (WORM) so they cannot be altered.
"""

import os
from datetime import datetime
from functools import partial
from typing import Protocol

import anyio
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from pazira_api.settings import Settings
from pazira_common.crypto import derive_key

_MAGIC = b"PZ1"


class FileCipher:
    def __init__(self, secret: bytes) -> None:
        self._secret = secret

    def _aead(self, tenant_id: str) -> AESGCM:
        return AESGCM(derive_key(self._secret, "file", tenant_id))

    def encrypt(self, tenant_id: str, data: bytes) -> bytes:
        nonce = os.urandom(12)
        return _MAGIC + nonce + self._aead(tenant_id).encrypt(nonce, data, tenant_id.encode())

    def decrypt(self, tenant_id: str, blob: bytes) -> bytes:
        if blob[:3] != _MAGIC:
            raise ValueError("unknown file envelope")
        nonce, sealed = blob[3:15], blob[15:]
        return self._aead(tenant_id).decrypt(nonce, sealed, tenant_id.encode())


class ObjectStore(Protocol):
    async def put(
        self, key: str, data: bytes, content_type: str, retain_until: datetime | None = None
    ) -> None: ...
    async def get(self, key: str) -> bytes: ...
    async def delete(self, key: str) -> None: ...
    async def exists(self, key: str) -> bool: ...


class S3ObjectStore:
    def __init__(self, settings: Settings) -> None:
        import boto3
        from botocore.config import Config

        self._bucket = settings.s3_bucket
        self._lock = settings.s3_object_lock
        self._client = boto3.client(
            "s3",
            endpoint_url=str(settings.s3_endpoint).rstrip("/") if settings.s3_endpoint else None,
            region_name=settings.s3_region,
            aws_access_key_id=settings.s3_access_key.get_secret_value() or None,
            aws_secret_access_key=settings.s3_secret_key.get_secret_value() or None,
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )

    async def put(
        self, key: str, data: bytes, content_type: str, retain_until: datetime | None = None
    ) -> None:
        extra: dict[str, object] = {"ServerSideEncryption": "AES256"}
        if retain_until is not None and self._lock:
            extra |= {"ObjectLockMode": "GOVERNANCE", "ObjectLockRetainUntilDate": retain_until}
        await anyio.to_thread.run_sync(
            partial(
                self._client.put_object,
                Bucket=self._bucket,
                Key=key,
                Body=data,
                ContentType=content_type,
                **extra,
            )
        )

    async def get(self, key: str) -> bytes:
        response = await anyio.to_thread.run_sync(
            partial(self._client.get_object, Bucket=self._bucket, Key=key)
        )
        body: bytes = await anyio.to_thread.run_sync(response["Body"].read)
        return body

    async def delete(self, key: str) -> None:
        await anyio.to_thread.run_sync(
            partial(self._client.delete_object, Bucket=self._bucket, Key=key)
        )

    async def exists(self, key: str) -> bool:
        try:
            await anyio.to_thread.run_sync(
                partial(self._client.head_object, Bucket=self._bucket, Key=key)
            )
        except Exception:
            return False
        return True


class Vault:
    """Encrypt-then-store and fetch-then-decrypt, keyed by tenant."""

    def __init__(self, store: ObjectStore, cipher: FileCipher) -> None:
        self.store = store
        self.cipher = cipher

    async def put(
        self,
        tenant_id: str,
        key: str,
        data: bytes,
        content_type: str,
        retain_until: datetime | None = None,
    ) -> None:
        await self.store.put(key, self.cipher.encrypt(tenant_id, data), content_type, retain_until)

    async def get(self, tenant_id: str, key: str) -> bytes:
        return self.cipher.decrypt(tenant_id, await self.store.get(key))

    async def delete(self, key: str) -> None:
        await self.store.delete(key)


def build_vault(settings: Settings) -> Vault:
    return Vault(S3ObjectStore(settings), FileCipher(settings.secret_bytes))
