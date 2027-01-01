"""Small helpers shared by the v1 routers: scope-bound contexts, If-Match and common models.

Each alias below is a request context with the scope checked, organisation membership resolved
and a transaction bound to the organisation by RLS; finer rules (HR, legal, manager-of, named
readers) are checked in the services so REST and MCP share them.
"""

from datetime import datetime
from typing import Annotated

from fastapi import Depends, Header, Response
from pydantic import BaseModel, ConfigDict

from pazira_api.concurrency import check_if_match, set_etag
from pazira_api.errors import problem_responses
from pazira_api.services.context import Ctx, PortalCtx, org_ctx, portal_ctx

IfMatch = Annotated[
    str | None,
    Header(alias="If-Match", description="The ETag you read; required to change this resource"),
]
ETAG_ERRORS = problem_responses(412, 428)

# Each handler returns materialized output. Finish the transaction before the first byte
# is sent so a follow-up request can use the result and commit errors can still be reported.
NewHiresRead = Annotated[Ctx, Depends(org_ctx("pazira.new_hires:read"), scope="function")]
NewHiresWrite = Annotated[Ctx, Depends(org_ctx("pazira.new_hires:write"), scope="function")]
NewHiresHuman = Annotated[
    Ctx, Depends(org_ctx("pazira.new_hires:write", human_only=True), scope="function")
]
TemplatesRead = Annotated[Ctx, Depends(org_ctx("pazira.templates:read"), scope="function")]
TemplatesWrite = Annotated[Ctx, Depends(org_ctx("pazira.templates:write"), scope="function")]
ContractsRead = Annotated[Ctx, Depends(org_ctx("pazira.contracts:read"), scope="function")]
ContractsWrite = Annotated[Ctx, Depends(org_ctx("pazira.contracts:write"), scope="function")]
ContractsHuman = Annotated[
    Ctx, Depends(org_ctx("pazira.contracts:write", human_only=True), scope="function")
]
DocumentsRead = Annotated[Ctx, Depends(org_ctx("pazira.documents:read"), scope="function")]
DocumentsWrite = Annotated[Ctx, Depends(org_ctx("pazira.documents:write"), scope="function")]
DocumentsHuman = Annotated[
    Ctx, Depends(org_ctx("pazira.documents:read", human_only=True), scope="function")
]
TasksRead = Annotated[Ctx, Depends(org_ctx("pazira.tasks:read"), scope="function")]
TasksWrite = Annotated[Ctx, Depends(org_ctx("pazira.tasks:write"), scope="function")]
CheckinsRead = Annotated[Ctx, Depends(org_ctx("pazira.checkins:read"), scope="function")]
CheckinsWrite = Annotated[Ctx, Depends(org_ctx("pazira.checkins:write"), scope="function")]
ProbationRead = Annotated[Ctx, Depends(org_ctx("pazira.probation:read"), scope="function")]
ProbationWrite = Annotated[Ctx, Depends(org_ctx("pazira.probation:write"), scope="function")]
ProbationHuman = Annotated[
    Ctx, Depends(org_ctx("pazira.probation:write", human_only=True), scope="function")
]
ReportsRead = Annotated[Ctx, Depends(org_ctx("pazira.reports:read"), scope="function")]
SettingsRead = Annotated[Ctx, Depends(org_ctx("pazira.settings:read"), scope="function")]
SettingsWrite = Annotated[Ctx, Depends(org_ctx("pazira.settings:write"), scope="function")]
SettingsHuman = Annotated[
    Ctx, Depends(org_ctx("pazira.settings:write", human_only=True), scope="function")
]
PortalRead = Annotated[PortalCtx, Depends(portal_ctx("pazira.portal:read"), scope="function")]
PortalWrite = Annotated[PortalCtx, Depends(portal_ctx("pazira.portal:write"), scope="function")]
PortalNoConsentRead = Annotated[
    PortalCtx, Depends(portal_ctx("pazira.portal:read", consent=False), scope="function")
]
PortalNoConsentWrite = Annotated[
    PortalCtx, Depends(portal_ctx("pazira.portal:write", consent=False), scope="function")
]
PortalUnclaimed = Annotated[
    PortalCtx,
    Depends(portal_ctx("pazira.portal:write", consent=False, claimed=False), scope="function"),
]


def guarded(response: Response, if_match: str | None, version: int) -> None:
    """412/428 before a change; set the new ETag with :func:`tag` after it."""
    check_if_match(if_match, version)


def optional_guard(if_match: str | None, version: int) -> None:
    """Actions (approve, send…) accept an optional If-Match: checked only when sent."""
    if if_match is not None:
        check_if_match(if_match, version)


def tag(response: Response, version: int) -> None:
    set_etag(response, version)


class Model(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Ok(BaseModel):
    ok: bool = True


class Link(BaseModel):
    """A short-lived signed link (60 seconds for documents, 15 minutes for exports)."""

    url: str
    expires_at: datetime | None = None
    watermark: str | None = None
