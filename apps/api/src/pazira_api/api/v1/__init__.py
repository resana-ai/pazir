"""Public API v1: one router per resource.

Every operation documents the standard RFC 9457 problems; routes that take ``If-Match`` add
``problem_responses(412, 428)``.
"""

from fastapi import APIRouter

from pazira_api.api.v1 import (
    calendar,
    checkins,
    contracts,
    copilot,
    documents,
    files,
    me,
    members,
    new_hires,
    offers,
    onboarding,
    ops,
    portal,
    reports,
    settings,
    templates,
)
from pazira_api.errors import STANDARD_ERRORS, problem_responses
from pazira_api.idempotency import IdempotentRoute

router = APIRouter(route_class=IdempotentRoute, responses=problem_responses(*STANDARD_ERRORS))
for module in (
    me,
    new_hires,
    offers,
    templates,
    contracts,
    documents,
    onboarding,
    checkins,
    reports,
    calendar,
    members,
    settings,
    portal,
    files,
    ops,
    copilot,
):
    router.include_router(module.router)
