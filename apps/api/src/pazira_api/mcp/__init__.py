"""MCP server of this product, mounted at ``/mcp`` (Streamable HTTP, stateless JSON).

Core's MCP gateway publishes the tools as ``pazira.<tool>`` and enforces each tool's authority class
(README §5). Tools here authenticate exactly like REST (same token, same scope) and answer
``pending_approval`` / ``requires_human`` per the contract instead of acting on their own.
"""

from collections.abc import Callable
from contextvars import ContextVar
from copy import deepcopy
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError as SdkToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from starlette.routing import Route
from starlette.types import ASGIApp

from pazira_api import __version__
from pazira_api.db import SessionMaker
from pazira_api.errors import Problem
from pazira_api.mcp.once import HEADER, Keep, MemoryKeep, Once
from pazira_api.platform import Platform
from pazira_api.ratelimit import Counter
from pazira_api.security import Principal, decode_token, ensure_relation, principal_from_claims
from pazira_api.settings import Settings
from pazira_api.storage import Vault


class Authority(StrEnum):
    READ = "read"
    WRITE = "write"
    OUTWARD = "outward"
    CRITICAL = "critical"


def annotations(authority: Authority) -> ToolAnnotations:
    """MCP hints that say the same as the class. Without them a read counted as a change here."""
    return ToolAnnotations(
        read_only_hint=authority is Authority.READ,
        destructive_hint=authority is Authority.CRITICAL,
        open_world_hint=authority in (Authority.OUTWARD, Authority.CRITICAL),
    )


# The running tool call's arguments as they arrived, before any default: Resana compares them with
# what a person approved.
arrived: ContextVar[dict[str, Any] | None] = ContextVar("pazira_mcp_arguments", default=None)


async def _caller(request: Any) -> str | None:
    """Who calls, from a verified token; None: the tool itself refuses the call."""
    auth = request.headers.get("authorization", "") if request is not None else ""
    if not auth.lower().startswith("bearer "):
        return None
    token = auth[7:].strip()
    try:
        claims = await decode_token(token)
        who = principal_from_claims(claims, token, request.headers.get("x-resana-org"))
    except Problem:
        return None
    return f"{who.org_id}|{who.sub}"


class Server(MCPServer[Any]):
    """Each call goes through :class:`Once`. ``keep`` is set by :func:`build_mcp`."""

    once = Once(asks_again=frozenset({"pending_approval"}))
    keep: Callable[[], Keep]

    def tool_named(self, name: str) -> Any:
        return self._tool_manager.get_tool(name)

    async def call_tool(
        self, name: str, arguments: dict[str, Any], context: Context[Any, Any] | None = None
    ) -> Any:
        tool = self._tool_manager.get_tool(name)
        hints = tool.annotations if tool is not None else None
        reads = bool(hints and hints.read_only_hint)
        request = context.request_context.request if context is not None else None
        key = request.headers.get(HEADER) if request is not None and not reads else None
        sent = deepcopy(arguments)

        async def run() -> Any:
            token = arrived.set(sent)
            try:
                return await super(Server, self).call_tool(name, arguments, context)
            finally:
                arrived.reset(token)

        who = await _caller(request) if tool is not None else None
        if who is None or tool is None:
            return await run()
        return await self.once(
            self.keep(),
            run,
            who=who,
            tool=name,
            arguments=sent,
            key=key,
            output=tool.output_schema,
            approved=bool(not reads and hints and hints.open_world_hint),
        )


@dataclass
class ToolDeps:
    sessionmaker: SessionMaker
    platform: Platform
    settings: Settings | None = None
    vault: Vault | None = None
    counter: Counter | None = None
    app: Any = None  # the API itself, for the tools that call one of its routes
    calls: Keep = field(default_factory=MemoryKeep)  # the memory of calls; Valkey once started


class ToolError(SdkToolError):
    """Shown to the agent as a tool error; carries the RFC 9457 slug for machines."""

    def __init__(self, slug: str, message: str) -> None:
        super().__init__(f"{slug}: {message}")
        self.slug = slug


async def authorize(
    ctx: Context, tool_deps: ToolDeps, *, scope: str, relations: tuple[str, ...] = ("member",)
) -> Principal:
    """Same checks as the REST endpoint the tool mirrors: valid token, scope, org relation."""
    request = ctx.request_context.request
    if request is None:
        raise ToolError("unauthenticated", "Authentication required")
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        raise ToolError("unauthenticated", "Authentication required")
    token = auth[7:]
    try:
        principal = principal_from_claims(
            await decode_token(token), token, request.headers.get("x-resana-org")
        )
        if scope not in principal.scopes:
            raise ToolError("insufficient-scope", f"Missing scope {scope}")
        await ensure_relation(tool_deps.platform, principal, *relations)
    except Problem as exc:
        raise ToolError(exc.slug, exc.title) from exc
    return principal


async def gate(
    tool_deps: ToolDeps,
    principal: Principal,
    *,
    authority: Authority,
    action: str,
    summary: dict[str, str] | None = None,
    review_url: str | None = None,
    draft_id: str | None = None,
) -> dict[str, Any] | None:
    """Return the contract response instead of acting, or ``None`` when the tool may proceed.

    - ``critical``: never executed from MCP → ``{"status": "requires_human", "draft_id": …}``.
    - ``outward`` by an agent outside its autonomy limits → ``{"status": "pending_approval",
    "approval_id": …}``. The yes covers the arguments as they arrived, so the same call passes
      once afterwards; ``summary`` and ``review_url`` are what the person reads.
    """
    if authority is Authority.CRITICAL:
        return {"status": "requires_human", "draft_id": draft_id}
    if authority is Authority.OUTWARD and principal.agent is not None:
        platform = tool_deps.platform
        content = arrived.get() or {}
        decision = await platform.policy_check(
            agent=principal.agent,
            on_behalf_of=principal.sub,
            action=action,
            org_id=principal.org_id,
            arguments=content,
            run_id=principal.run_id,
        )
        if decision == "deny":
            raise ToolError("forbidden", "Not allowed by the autonomy policy")
        if decision == "approval":
            approval_id = await platform.request_approval(
                agent=principal.agent,
                on_behalf_of=principal.sub,
                action=action,
                payload=content,
                org_id=principal.org_id,
                summary=summary,
                review_url=review_url,
            )
            return {"status": "pending_approval", "approval_id": approval_id}
    return None


def build_mcp(settings: Settings, tool_deps: ToolDeps) -> tuple[MCPServer[Any], ASGIApp]:
    from pazira_api.mcp.tools import CATALOG, register

    server = Server(
        "pazira",
        version=__version__,
        instructions=(
            "Pazira (onboarding and contracts for new hires). Respect the authority class of "
            "every tool: sending a contract may need a person's approval and a probation decision "
            "is always a person's. Outputs never contain national ids, Sheba numbers, document "
            "contents, amounts or check-in text; get_new_hire_form gives an assistant the masked "
            "values only. Ids come from the list tools: list_new_hires for a person, "
            "list_contracts "
            "for a contract, list_probation_reviews for a review, list_onboarding_templates for "
            "a template, list_check_ins for a check-in. get_calendar answers what is coming "
            "up on which day."
        ),
    )
    server.keep = lambda: tool_deps.calls
    register(server, tool_deps)
    for name, (authority, _) in CATALOG.items():
        if (tool := server.tool_named(name)) is not None:
            tool.annotations = annotations(authority)
    app = server.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(allowed_hosts=settings.mcp_allowed_hosts),
    )
    # Alias the SDK route inside its ASGI app so both URLs retain all transport checks.
    transport = next(r for r in app.routes if isinstance(r, Route) and r.path == "/mcp")
    app.router.routes.append(Route("/mcp/", endpoint=transport.endpoint, methods=transport.methods))
    return server, app
