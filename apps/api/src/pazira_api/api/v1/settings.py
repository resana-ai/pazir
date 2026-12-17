"""Settings and customer webhooks (product doc §6 "منبع: تنظیمات و وب‌هوک مشتری")."""

from typing import Any

from fastapi import APIRouter, Response, status

from pazira_api.api.v1._shared import SettingsHuman, SettingsRead, SettingsWrite
from pazira_api.errors import Problem
from pazira_api.idempotency import IdempotentRoute
from pazira_api.schemas.people import (
    CheckInSettingsIn,
    DeliveryList,
    DeliveryOut,
    EmployerIn,
    HolidayList,
    HolidayOut,
    HolidaysIn,
    PortalSettingsIn,
    ProbationSettingsIn,
    ReadersIn,
    ReadersOut,
    RemindersIn,
    RequirementList,
    RequirementOut,
    RequirementsIn,
    RetentionIn,
    SecretOut,
    SettingsSection,
    SignatoriesIn,
    SignatoryList,
    SignatoryOut,
    SigningIn,
    WebhookIn,
    WebhookList,
    WebhookOut,
    WebhookPatch,
)
from pazira_api.services import settings as org
from pazira_api.services.context import Ctx

router = APIRouter(tags=["settings"], route_class=IdempotentRoute)

SECTIONS: dict[str, tuple[str, type[Any]]] = {
    "employer": ("employer", EmployerIn),
    "signing": ("signing", SigningIn),
    "reminders": ("reminders", RemindersIn),
    "retention": ("retention", RetentionIn),
    "probation": ("probation", ProbationSettingsIn),
    "check-ins": ("checkins", CheckInSettingsIn),
    "portal": ("portal", PortalSettingsIn),
}


async def section_out(ctx: Ctx, name: str) -> SettingsSection:
    row = await org.org_settings(ctx.session, ctx.tenant_id)
    values = org.section(row, name)
    if name == "employer":
        values = {**values, "insurance_task_due_day": row.insurance_task_due_day}
    return SettingsSection.model_validate({"section": name, "version": row.version, **values})


def _hr(ctx: Ctx) -> None:
    ctx.require_hr()


async def _put(ctx: Ctx, section: str, values: dict[str, Any]) -> SettingsSection:
    name = SECTIONS[section][0]
    if name == "retention":
        ctx.require_admin()
    else:
        _hr(ctx)
    if name == "employer":
        row = await org.org_settings(ctx.session, ctx.tenant_id)
        row.insurance_task_due_day = values.pop("insurance_task_due_day", None)
    await org.update_section(ctx, name, values)
    return await section_out(ctx, name)


@router.put("/settings/employer", summary="Employer profile and workplaces")
async def put_employer(body: EmployerIn, ctx: SettingsWrite) -> SettingsSection:
    return await _put(ctx, "employer", body.model_dump())


@router.put("/settings/signing", summary="Signature methods and deadlines")
async def put_signing(body: SigningIn, ctx: SettingsWrite) -> SettingsSection:
    return await _put(ctx, "signing", body.model_dump())


@router.put("/settings/reminders", summary="Reminders and escalation")
async def put_reminders(body: RemindersIn, ctx: SettingsWrite) -> SettingsSection:
    return await _put(ctx, "reminders", body.model_dump())


@router.put("/settings/retention", summary="Retention within the allowed caps (owner/admin)")
async def put_retention(body: RetentionIn, ctx: SettingsWrite) -> SettingsSection:
    return await _put(ctx, "retention", body.model_dump())


@router.put("/settings/probation", summary="Alert days and who decides")
async def put_probation(body: ProbationSettingsIn, ctx: SettingsWrite) -> SettingsSection:
    return await _put(ctx, "probation", body.model_dump())


@router.put("/settings/check-ins", summary="Check-in schedule and sharing default")
async def put_checkins(body: CheckInSettingsIn, ctx: SettingsWrite) -> SettingsSection:
    return await _put(ctx, "check-ins", body.model_dump())


@router.put("/settings/portal", summary="Portal welcome text and HR contact")
async def put_portal(body: PortalSettingsIn, ctx: SettingsWrite) -> SettingsSection:
    return await _put(ctx, "portal", body.model_dump())


@router.get("/settings/signatories", summary="Authorised signatories")
async def get_signatories(ctx: SettingsRead) -> SignatoryList:
    _hr(ctx)
    return SignatoryList(
        items=[SignatoryOut.model_validate(s) for s in await org.signatories(ctx.session)]
    )


@router.put("/settings/signatories", summary="Replace the signatories (authority and order)")
async def put_signatories(body: SignatoriesIn, ctx: SettingsWrite) -> SignatoryList:
    _hr(ctx)
    rows = await org.replace_signatories(ctx, [i.model_dump(mode="json") for i in body.items])
    return SignatoryList(items=[SignatoryOut.model_validate(s) for s in rows])


@router.get("/settings/sensitive-readers", summary="Named readers of sensitive documents")
async def get_readers(ctx: SettingsRead) -> ReadersOut:
    ctx.require_admin()
    row = await org.org_settings(ctx.session, ctx.tenant_id)
    return ReadersOut(user_ids=list(row.sensitive_readers or []))


@router.put(
    "/settings/sensitive-readers",
    summary="At most three named people (owner/admin; written to audit)",
)
async def put_readers(body: ReadersIn, ctx: SettingsHuman) -> ReadersOut:
    return ReadersOut(user_ids=await org.replace_sensitive_readers(ctx, body.user_ids))


@router.get("/settings/documents", summary="Required documents with their reasons")
async def get_requirements(ctx: SettingsRead) -> RequirementList:
    _hr(ctx)
    rows = await org.document_requirements(ctx.session, ctx.tenant_id)
    return RequirementList(items=[RequirementOut.model_validate(r) for r in rows])


@router.put(
    "/settings/documents",
    summary="Change requirements (a sensitive one needs a written justification)",
)
async def put_requirements(body: RequirementsIn, ctx: SettingsWrite) -> RequirementList:
    rows = await org.update_requirements(ctx, [i.model_dump(exclude_none=True) for i in body.items])
    return RequirementList(items=[RequirementOut.model_validate(r) for r in rows])


@router.get("/settings/holidays", summary="Official holidays and the organisation's days off")
async def get_holidays(ctx: SettingsRead) -> HolidayList:
    _hr(ctx)
    return HolidayList(
        items=[HolidayOut.model_validate(h) for h in await org.org_holidays(ctx.session)]
    )


@router.put("/settings/holidays", summary="Replace the organisation's own days off")
async def put_holidays(body: HolidaysIn, ctx: SettingsWrite) -> HolidayList:
    rows = await org.replace_org_holidays(ctx, [i.model_dump(mode="json") for i in body.items])
    return HolidayList(items=[HolidayOut.model_validate(h) for h in rows])


# --- customer webhooks (Core integrations) -------------------------------------------------------


def _hook(item: Any) -> WebhookOut:
    return WebhookOut(
        id=item.id, url=item.url, events=item.events, active=item.active, created_at=item.created_at
    )


@router.get("/webhooks", summary="Webhook subscriptions to Pazira's public events")
async def list_webhooks(ctx: SettingsRead) -> WebhookList:
    ctx.require_admin()
    hooks = await ctx.platform.webhooks_list(org_id=ctx.tenant_id)
    return WebhookList(items=[_hook(h) for h in hooks])


@router.post("/webhooks", status_code=status.HTTP_201_CREATED, summary="Subscribe a URL")
async def create_webhook(body: WebhookIn, ctx: SettingsWrite) -> WebhookOut:
    ctx.require_admin()
    plan = await ctx.platform.entitlements(ctx.tenant_id)
    cap = plan.limit("webhooks")  # a count: 0 none, -1 no cap
    if cap == 0:
        raise Problem(403, "plan-limit-reached", "Plan limit reached", limit="webhooks")
    existing = await ctx.platform.webhooks_list(org_id=ctx.tenant_id)
    if cap >= 0 and len(existing) >= cap:
        raise Problem(403, "plan-limit-reached", "Plan limit reached", limit="webhooks")
    hook = await ctx.platform.webhook_create(
        org_id=ctx.tenant_id, url=body.url, events=list(body.events)
    )
    ctx.audit("webhook.create", hook.id)
    return _hook(hook)


@router.get("/webhooks/{webhook_id}", summary="A subscription")
async def get_webhook(webhook_id: str, ctx: SettingsRead) -> WebhookOut:
    ctx.require_admin()
    for hook in await ctx.platform.webhooks_list(org_id=ctx.tenant_id):
        if hook.id == webhook_id:
            return _hook(hook)
    raise Problem(404, "not-found", "Not found")


@router.patch("/webhooks/{webhook_id}", summary="Change events or URL")
async def patch_webhook(webhook_id: str, body: WebhookPatch, ctx: SettingsWrite) -> WebhookOut:
    ctx.require_admin()
    hook = await ctx.platform.webhook_update(
        org_id=ctx.tenant_id, webhook_id=webhook_id, url=body.url, events=body.events
    )
    ctx.audit("webhook.update", webhook_id)
    return _hook(hook)


@router.delete(
    "/webhooks/{webhook_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a subscription",
)
async def delete_webhook(webhook_id: str, ctx: SettingsWrite) -> Response:
    ctx.require_admin()
    await ctx.platform.webhook_delete(org_id=ctx.tenant_id, webhook_id=webhook_id)
    ctx.audit("webhook.delete", webhook_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/webhooks/{webhook_id}/test", summary="Send a test event")
async def test_webhook(webhook_id: str, ctx: SettingsWrite) -> DeliveryOut:
    ctx.require_admin()
    delivery = await ctx.platform.webhook_test(org_id=ctx.tenant_id, webhook_id=webhook_id)
    return DeliveryOut.model_validate(delivery.model_dump())


@router.post("/webhooks/{webhook_id}/rotate-secret", summary="Rotate the signing secret")
async def rotate_secret(webhook_id: str, ctx: SettingsHuman) -> SecretOut:
    ctx.require_admin()
    secret = await ctx.platform.webhook_rotate_secret(org_id=ctx.tenant_id, webhook_id=webhook_id)
    ctx.audit("webhook.rotate_secret", webhook_id)
    return SecretOut(secret=secret)


@router.get("/webhooks/{webhook_id}/deliveries", summary="Deliveries and retries")
async def deliveries(webhook_id: str, ctx: SettingsRead) -> DeliveryList:
    ctx.require_admin()
    rows = await ctx.platform.webhook_deliveries(org_id=ctx.tenant_id, webhook_id=webhook_id)
    return DeliveryList(items=[DeliveryOut.model_validate(d.model_dump()) for d in rows])


# registered last so the fixed paths above win
@router.get(
    "/settings/{section}",
    summary="One settings section (employer, signing, "
    "reminders, retention, probation, check-ins, portal)",
)
async def get_section(section: str, ctx: SettingsRead) -> SettingsSection:
    if section not in SECTIONS:
        raise Problem(404, "not-found", "Unknown settings section")
    _hr(ctx)
    return await section_out(ctx, SECTIONS[section][0])
