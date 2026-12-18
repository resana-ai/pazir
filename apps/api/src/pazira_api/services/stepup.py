"""Step-up codes bound to one document version and one signer (product doc §4 "امضای step-up").

The code is issued by Core ``identity`` (``POST /platform/v1/otp``) with a binding of
``purpose:subject:sha256:signer``; Pazira keeps the challenge (5 minutes, 5 attempts) and refuses
a code for any other version of the document. Codes may be typed with Persian or Arabic digits.
"""

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy import update as sa_update

from pazira_api.db import set_tenant
from pazira_api.domain.lifecycle import DomainError
from pazira_api.errors import Problem
from pazira_api.ids import new_id
from pazira_api.models import SignatureChallenge
from pazira_api.ratelimit import limit
from pazira_api.services.context import Ctx
from pazira_common.persian import to_latin_digits

MAX_ATTEMPTS = 5


async def issue(
    ctx: Ctx,
    *,
    subject_id: str,
    purpose: str,
    signer_role: str,
    document_sha256: str,
    destination: str,
) -> SignatureChallenge:
    """Rate limits: 3 codes per 15 minutes and 10 per day for the same document and signer."""
    key = f"otp:{purpose}:{subject_id}:{ctx.actor}"
    await limit(ctx.counter, f"{key}:15m", max_hits=3, window_seconds=900)
    await limit(ctx.counter, f"{key}:1d", max_hits=10, window_seconds=86_400)
    # earlier codes for the same document and signer stop working
    for previous in (
        await ctx.session.scalars(
            select(SignatureChallenge).where(
                SignatureChallenge.contract_id == subject_id,
                SignatureChallenge.purpose == purpose,
                SignatureChallenge.signer_user_id == ctx.actor,
                SignatureChallenge.status == "issued",
            )
        )
    ).all():
        previous.status = "replaced"
    otp = await ctx.platform.send_otp(
        destination=destination,
        purpose=f"pazira.{purpose}",
        binding=f"{purpose}:{subject_id}:{document_sha256}:{ctx.actor}",
    )
    challenge = SignatureChallenge(
        id=new_id("sch"),
        tenant_id=ctx.tenant_id,
        contract_id=subject_id,
        purpose=purpose,
        signer_role=signer_role,
        signer_user_id=ctx.actor,
        document_sha256=document_sha256,
        otp_ref=otp.id,
        expires_at=ctx.now + timedelta(seconds=ctx.settings.otp_ttl_seconds),
    )
    ctx.session.add(challenge)
    await ctx.session.flush()
    ctx.audit(f"{purpose}.challenge", subject_id, signer_role=signer_role)
    return challenge


async def _count_attempt(ctx: Ctx, challenge_id: str) -> int | None:
    """Count one attempt in its own transaction, so a wrong code is remembered even though the
    request itself fails; ``None`` when the challenge is expired, used or locked."""
    if ctx.sessionmaker is None:
        raise RuntimeError("step-up verification needs a request context")
    async with ctx.sessionmaker() as session, session.begin():
        await set_tenant(session, ctx.tenant_id)
        attempts = await session.scalar(
            sa_update(SignatureChallenge)
            .where(
                SignatureChallenge.id == challenge_id,
                SignatureChallenge.status == "issued",
                SignatureChallenge.expires_at > ctx.now,
            )
            .values(attempts=SignatureChallenge.attempts + 1)
            .returning(SignatureChallenge.attempts)
        )
        if attempts is not None and attempts >= MAX_ATTEMPTS:
            await session.execute(
                sa_update(SignatureChallenge)
                .where(SignatureChallenge.id == challenge_id)
                .values(status="locked")
            )
        return attempts


async def verify(
    ctx: Ctx,
    *,
    challenge_id: str,
    subject_id: str,
    purpose: str,
    signer_role: str,
    code: str,
    document_sha256: str,
) -> SignatureChallenge:
    """Check the code; the caller records the signature in the same transaction."""
    challenge = await ctx.session.get(SignatureChallenge, challenge_id)
    if (
        challenge is None
        or challenge.contract_id != subject_id
        or challenge.purpose != purpose
        or challenge.signer_user_id != ctx.actor
        or challenge.signer_role != signer_role
    ):
        raise Problem(404, "not-found", "Unknown code request")
    if challenge.document_sha256 != document_sha256:
        raise DomainError("document-hash-mismatch", "The document changed after the code", 409)
    attempts = await _count_attempt(ctx, challenge_id)
    if attempts is None or attempts > MAX_ATTEMPTS:
        raise DomainError("otp-expired", "The code expired or is locked", 410)
    proof = await ctx.platform.verify_otp(
        otp_id=challenge.otp_ref, code=to_latin_digits(code.strip())
    )
    if proof is None:
        raise DomainError(
            "otp-invalid",
            "The code is not correct",
            422,
            attempts_remaining=MAX_ATTEMPTS - attempts,
        )
    await ctx.session.refresh(challenge)
    challenge.status = "used"
    await ctx.session.flush()
    return challenge
