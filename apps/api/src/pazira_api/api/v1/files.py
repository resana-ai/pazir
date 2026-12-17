"""``GET /v1/files/{token}``: the bytes behind a short-lived signed link (product doc §3: a
document link lives 60 seconds; the viewer shows the watermark and nothing is cached)."""

from datetime import UTC, datetime
from urllib.parse import quote

from fastapi import APIRouter, Request, Response

from pazira_api import filelinks
from pazira_api.errors import problem_responses
from pazira_api.idempotency import IdempotentRoute

router = APIRouter(tags=["files"], route_class=IdempotentRoute)


@router.get(
    "/files/{token}",
    summary="Download through a signed link (no other credential is needed or accepted)",
    response_class=Response,
    responses={
        200: {"content": {"application/octet-stream": {}}, "description": "The file"},
        **problem_responses(410),
    },
    openapi_extra={"security": []},
)
async def get_file(token: str, request: Request) -> Response:
    state = request.app.state
    clock = getattr(state, "clock", None)
    now = clock() if clock else datetime.now(UTC)
    link = filelinks.verify(state.settings.secret_bytes, token, now)
    content = await state.vault.get(link.tenant_id, link.key)
    headers = {
        "Cache-Control": "no-store",
        "Content-Disposition": f"{link.disposition}; filename*=UTF-8''{quote(link.filename)}",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; sandbox",
    }
    if link.watermark:
        headers["X-Pazira-Watermark"] = quote(link.watermark)
    return Response(content, media_type=link.content_type, headers=headers)
