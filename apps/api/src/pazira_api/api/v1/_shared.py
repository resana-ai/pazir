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

NewHiresRead = Annotated[Ctx, Depends(org_ctx("pazira.new_hires:read"))]
NewHiresWrite = Annotated[Ctx, Depends(org_ctx("pazira.new_hires:write"))]
NewHiresHuman = Annotated[Ctx, Depends(org_ctx("pazira.new_hires:write", human_only=True))]
TemplatesRead = Annotated[Ctx, Depends(org_ctx("pazira.templates:read"))]
TemplatesWrite = Annotated[Ctx, Depends(org_ctx("pazira.templates:write"), scope="function")]
ContractsRead = Annotated[Ctx, Depends(org_ctx("pazira.contracts:read"))]
ContractsWrite = Annotated[Ctx, Depends(org_ctx("pazira.contracts:write"))]
ContractsHuman = Annotated[Ctx, Depends(org_ctx("pazira.contracts:write", human_only=True))]
DocumentsRead = Annotated[Ctx, Depends(org_ctx("pazira.documents:read"))]
DocumentsWrite = Annotated[Ctx, Depends(org_ctx("pazira.documents:write"))]
DocumentsHuman = Annotated[Ctx, Depends(org_ctx("pazira.documents:read", human_only=True))]
TasksRead = Annotated[Ctx, Depends(org_ctx("pazira.tasks:read"))]
TasksWrite = Annotated[Ctx, Depends(org_ctx("pazira.tasks:write"))]
CheckinsRead = Annotated[Ctx, Depends(org_ctx("pazira.checkins:read"))]
CheckinsWrite = Annotated[Ctx, Depends(org_ctx("pazira.checkins:write"))]
ProbationRead = Annotated[Ctx, Depends(org_ctx("pazira.probation:read"))]
ProbationWrite = Annotated[Ctx, Depends(org_ctx("pazira.probation:write"))]
ProbationHuman = Annotated[Ctx, Depends(org_ctx("pazira.probation:write", human_only=True))]
ReportsRead = Annotated[Ctx, Depends(org_ctx("pazira.reports:read"))]
SettingsRead = Annotated[Ctx, Depends(org_ctx("pazira.settings:read"))]
SettingsWrite = Annotated[Ctx, Depends(org_ctx("pazira.settings:write"))]
SettingsHuman = Annotated[Ctx, Depends(org_ctx("pazira.settings:write", human_only=True))]
PortalRead = Annotated[PortalCtx, Depends(portal_ctx("pazira.portal:read"))]
PortalWrite = Annotated[PortalCtx, Depends(portal_ctx("pazira.portal:write"))]
PortalNoConsentRead = Annotated[PortalCtx, Depends(portal_ctx("pazira.portal:read", consent=False))]
PortalNoConsentWrite = Annotated[
    PortalCtx, Depends(portal_ctx("pazira.portal:write", consent=False), scope="function")
]
PortalUnclaimed = Annotated[
    PortalCtx, Depends(portal_ctx("pazira.portal:write", consent=False, claimed=False))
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
