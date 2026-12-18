"""Letters from base or organization-approved templates.

A letter is only published to the portal by an HR action (product doc §3 "نامه و پیامد").
"""

import hashlib
import html as html_lib
from typing import Any

from sqlalchemy import select

from pazira_api.domain.templates import render_text
from pazira_api.errors import Problem
from pazira_api.ids import new_id
from pazira_api.models import Letter, NewHire
from pazira_api.services import notify
from pazira_api.services import settings as org
from pazira_api.services import templates as tpl
from pazira_api.services.context import Ctx

FIELDS: dict[str, dict[str, Any]] = {
    "start_date": {"type": "date"},
    "extend_until": {"type": "date"},
    "date": {"type": "date"},
    "items": {"type": "raw"},
}


async def issue(
    ctx: Ctx, hire: NewHire, kind: str, values: dict[str, Any], *, publish: bool
) -> Letter:
    template = await tpl.letter_template_for(ctx, kind)
    row = await org.org_settings(ctx.session, ctx.tenant_id)
    employer = org.section(row, "employer")
    names = {m.user_id: m.name for m in await ctx.platform.org_members(ctx.tenant_id)}
    merged = {
        "employee_name": hire.name_fa,
        "employer_legal_name": employer.get("legal_name") or "",
        "position_title": hire.position_title,
        "start_date": hire.start_date.isoformat(),
        "buddy_name": names.get(hire.buddy_user_id or "", "—"),
        "date": ctx.now.date().isoformat(),
        **values,
    }
    paragraphs = [p.strip() for p in template.body.split("\n\n") if p.strip()]
    body = "\n".join(f"<p>{render_text(p, merged, FIELDS, 'fa')}</p>" for p in paragraphs)
    # letter templates are written in Persian; they are issued in the language they were written in
    html = (
        '<article class="letter" dir="rtl" lang="fa">'
        f"<h1>{html_lib.escape(template.title)}</h1>{body}</article>"
    )
    letter = Letter(
        id=new_id("ltr"),
        tenant_id=ctx.tenant_id,
        new_hire_id=hire.id,
        kind=kind,
        letter_template_id=template.id,
        body_cipher=ctx.enc(html),
        created_by=ctx.actor,
    )
    try:
        file_id = await ctx.platform.render_document(
            template=f"pazira.letter.{kind}",
            data={
                "html": html,
                "source_sha256": hashlib.sha256(html.encode()).hexdigest(),
                "lines": [f"Letter {letter.id} ({kind})", f"New hire: {hire.id}"],
            },
        )
        content = await ctx.platform.download_file(file_id)
        await ctx.platform.delete_file(file_id)
        letter.file_key = f"{ctx.tenant_id}/letters/{letter.id}.pdf"
        await ctx.vault.put(ctx.tenant_id, letter.file_key, content, "application/pdf")
    except Problem:
        letter.file_key = None  # the HTML letter is still published; the PDF can be re-rendered
    ctx.session.add(letter)
    if publish:
        await publish_letter(ctx, hire, letter)
    await ctx.session.flush()
    ctx.audit("letter.issue", letter.id, new_hire_id=hire.id, kind=kind)
    return letter


async def publish_letter(ctx: Ctx, hire: NewHire, letter: Letter) -> None:
    letter.published_at = ctx.now
    if hire.resana_user_id:
        await notify.send(
            ctx.platform,
            template="letter_published",
            org_id=ctx.tenant_id,
            user_id=hire.resana_user_id,
            locale=hire.language,
            channels=["in_app", "email"],
            data={
                "company": await org.company_name(ctx.session, ctx.tenant_id),
                "link": f"{str(ctx.settings.portal_url).rstrip('/')}/my-data",
            },
            key=f"letter:{letter.id}",
        )


async def for_hire(ctx: Ctx, hire_id: str, *, published_only: bool) -> list[Letter]:
    stmt = select(Letter).where(Letter.new_hire_id == hire_id)
    if published_only:
        stmt = stmt.where(Letter.published_at.is_not(None))
    return list((await ctx.session.scalars(stmt.order_by(Letter.created_at))).all())
