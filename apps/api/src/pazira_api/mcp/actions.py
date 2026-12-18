"""The tools that mirror one action of a page.

An action names a REST route. Its input schema is the route's own model and its handler calls that
route inside this process with the caller's own token, so rights, organisation, rules and records
are the route's. An answer holds only the fields the action names in ``keep``. An ``outward``
action waits for the person's yes (:func:`pazira_api.mcp.gate`) before its route is called.
"""

import inspect
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import cache
from typing import Annotated, Any, get_args, get_origin
from urllib.parse import quote

import httpx
from fastapi.routing import APIRoute
from mcp.server.mcpserver import Context, MCPServer
from pydantic import BaseModel, Field, TypeAdapter, ValidationError
from pydantic.fields import FieldInfo

from pazira_api.mcp import Authority, ToolDeps, ToolError, authorize, gate
from pazira_api.mcp.needed import decides, left_out
from pazira_api.mcp.rows import Rows, RowsFrom
from pazira_api.services.context import Ctx

IDENTIFIER = r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$"
PATH_PART = re.compile(r"{(\w+)}")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
MOBILE = re.compile(r"(?<!\d)(?:\+98|0098|0)9\d{9}(?!\d)")
# what a change answers with, beside the fields an action names itself
CHANGED = frozenset({"id", "status", "version", "items", "results", "ok", "error", "kind"})
MOST_ROWS = 20
MOST_ASKED = 100
MOST_TEXT = 4000


@dataclass(frozen=True, slots=True)
class Action:
    name: str
    route: str
    kind: str
    scope: str
    description: str
    keep: tuple[str, ...] = ()
    page: str = ""
    undo: str = ""
    query: tuple[str, ...] = ()
    omit: tuple[str, ...] = ()
    allowed: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    check: str = ""  # an outward action looks its record up here before a person is asked
    among: str = ""  # ... and this id must be one of the rows found there
    hr: bool = True  # an outward action of HR only; else the route's own rule decides
    asks: tuple[str, str] = ("", "")  # what the person is asked, in Persian and English


@dataclass(frozen=True, slots=True)
class Call:
    method: str
    path: str
    query: dict[str, Any]
    body: Any
    tagged: bool


@cache
def api_routes() -> dict[str, APIRoute]:
    from pazira_api.api.v1 import (
        checkins,
        contracts,
        copilot,
        documents,
        members,
        new_hires,
        onboarding,
        settings,
        templates,
    )

    modules = (
        checkins,
        contracts,
        copilot,
        documents,
        members,
        new_hires,
        onboarding,
        settings,
        templates,
    )
    return {
        f"{method} {route.path}": route
        for module in modules
        for route in module.router.routes
        if isinstance(route, APIRoute)
        for method in route.methods or ()
    }


def body_type(route: APIRoute) -> type[BaseModel] | None:
    for spec in inspect.signature(route.endpoint, eval_str=True).parameters.values():
        if isinstance(spec.annotation, type) and issubclass(spec.annotation, BaseModel):
            return spec.annotation
    return None


def _optional(annotation: Any) -> Any:
    return annotation if type(None) in get_args(annotation) else annotation | None


def _field_type(info: FieldInfo, needed: bool) -> tuple[Any, Any]:
    kind = Annotated[(info.annotation, *info.metadata)] if info.metadata else info.annotation
    if needed:
        return kind, inspect.Parameter.empty
    default = info.get_default(call_default_factory=True)
    note = None if default in (None, [], {}) else f"default: {default}"
    return Annotated[_optional(kind), Field(description=note)], None


def reached(action: Action, route: APIRoute, known: Mapping[str, Any]) -> dict[str, Any]:
    """How a read tool gets at the rows that did not fit into its first answer."""
    if action.kind != "read":
        return {}
    found: dict[str, Any] = {"rows_from": (RowsFrom | None, None)}
    if "cursor" in inspect.signature(route.endpoint).parameters and "cursor" not in known:
        found["cursor"] = (str | None, None)
    return found


def answered(res: httpx.Response, call: Call, first: int | None, show: Any) -> dict[str, Any]:
    """What the assistant sees of an answer, with a word about every list that was cut."""
    if not res.content:
        return {}
    raw = res.json()
    rows = Rows(first, MOST_ROWS, int(call.query.get("limit") or 0))
    data = show(raw, rows)
    out = data if isinstance(data, dict) else {"items": data}
    out |= rows.told()
    if isinstance(raw, dict) and raw.get("next_cursor"):
        out["next_cursor"] = raw["next_cursor"]
        out["more"] = "There are more rows: call again with cursor set to next_cursor."
    return out


def parameters(action: Action) -> dict[str, tuple[Any, Any]]:
    route, empty = api_routes()[action.route], inspect.Parameter.empty
    found: dict[str, tuple[Any, Any]] = {}
    for name in PATH_PART.findall(action.route + action.check):
        choices = action.allowed.get(name)
        rule = Field(pattern=IDENTIFIER)
        if choices:
            rule = Field(pattern=f"^({'|'.join(choices)})$", description=" or ".join(choices))
        found[name] = (Annotated[str, rule], empty)
    given = inspect.signature(route.endpoint, eval_str=True).parameters
    for name in action.query:
        kind = given[name].annotation
        kind = get_args(kind)[0] if get_origin(kind) is Annotated else kind
        needed = given[name].default is empty
        found[name.rstrip("_")] = (kind, empty) if needed else (_optional(kind), None)
    body = body_type(route)
    # a PUT replaces the whole section: a value left out would fall back to its default unnoticed
    method = action.route.split(" ", 1)[0]
    if body is not None:
        for name, info in body.model_fields.items():
            if name not in found and name not in action.omit:
                found[name] = _field_type(info, decides(info, method, action.kind))
    found |= reached(action, route, found)
    return dict(sorted(found.items(), key=lambda item: item[1][1] is not empty))


def shown(value: Any, rows: Rows, keep: frozenset[str], name: str = "") -> Any:
    """Only the named fields, at any depth, with a phone number or address inside a text hidden."""
    if isinstance(value, dict):
        return {
            k: shown(v, rows, keep, f"{name}.{k}".strip(".")) for k, v in value.items() if k in keep
        }
    if isinstance(value, list):
        return [shown(v, rows, keep, name) for v in rows.cut(name or "items", value)]
    if isinstance(value, str):
        text = MOBILE.sub("[phone]", EMAIL.sub("[email]", value))
        return text if len(text) <= MOST_TEXT else text[:MOST_TEXT] + "…"
    return value


def fill(path: str, values: Mapping[str, Any]) -> str:
    def one(match: re.Match[str]) -> str:
        value = str(values.get(match[1]) or "")
        if not re.fullmatch(IDENTIFIER, value):
            raise ToolError("validation-error", f"{match[1]} is needed")
        return quote(value, safe="")

    return PATH_PART.sub(one, path)


def _names(value: Any) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {n for v in value.values() for n in _names(v)}
    return {n for v in value for n in _names(v)} if isinstance(value, list) else set()


def prepare(action: Action, values: dict[str, Any]) -> Call:
    route = api_routes()[action.route]
    method, path = action.route.split(" ", 1)
    plain = TypeAdapter(Any)
    query = {}
    for name in action.query:
        spoken = name.rstrip("_")
        if spoken in values:
            query[spoken] = plain.dump_python(values[spoken], mode="json")
    names = inspect.signature(route.endpoint).parameters
    if "limit" in names:
        query["limit"] = MOST_ROWS if "cursor" in names else MOST_ASKED
    if "cursor" in names and values.get("cursor"):
        query["cursor"] = values["cursor"]
    model, body = body_type(route), None
    if model is not None:
        given = {
            k: v for k, v in values.items() if k in model.model_fields and k not in action.omit
        }
        body = plain.dump_python(given, mode="json", exclude_unset=True)
        if barred := _names(body) & set(action.omit):
            raise ToolError(
                "validation-error", f"{', '.join(sorted(barred))} can only be changed on the page"
            )
        if missing := left_out(model, body, method, action.kind, action.omit):
            raise ToolError("validation-error", missing)
        try:
            model.model_validate(body)
        except ValidationError as exc:
            wrong = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
            raise ToolError("validation-error", wrong[:800]) from exc
    return Call(method, fill(path, values), query, body, "if_match" in names)


async def request(
    app: Any, call: Call, headers: Mapping[str, str], tag: str | None = None
) -> httpx.Response:
    """The route itself, inside this process, with the caller's own token."""
    sent = {**headers, "If-Match": tag} if tag else dict(headers)
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://pazira") as client:
        return await client.request(
            call.method,
            f"/v1{call.path}",
            params=call.query,
            json=call.body,
            headers=sent,
            timeout=60,
        )


def refused(res: httpx.Response) -> ToolError:
    try:
        data = res.json()
    except ValueError:
        data = {}
    if not isinstance(data, dict):
        data = {}
    slug = str(data.get("type") or "error").rsplit("/", 1)[-1]
    text = str(data.get("detail") or data.get("title") or "Pazira could not do this")
    if errors := data.get("errors"):
        text = f"{text}: {str(errors)[:600]}"
    return ToolError(slug, f"{text}. Nothing was changed.")


async def current_tag(app: Any, call: Call, headers: Mapping[str, str]) -> str | None:
    """The version the change is made on, so a later edit by someone else is not overwritten."""
    if not call.tagged:
        return None
    res = await request(app, Call("GET", call.path, {}, None, False), headers)
    if not res.is_success:
        raise refused(res)
    tag: str | None = res.headers.get("etag")
    return tag


async def person_step(
    deps: ToolDeps, ctx: Context, step: str, record_id: str | None, scope: str
) -> dict[str, Any]:
    """The page where a person does ``step``. Nothing is changed or prepared."""
    from pazira_api.mcp.catalog import STEPS
    from pazira_api.mcp.tools import _run, _web

    if step not in STEPS:
        raise ToolError("validation-error", "step is one of: " + ", ".join(STEPS))
    page, check = STEPS[step]
    values = {"record_id": record_id}
    path = fill(page, values)
    principal = await authorize(ctx, deps, scope=scope)
    if check:
        headers = {
            "Authorization": f"Bearer {principal.token}",
            "X-Resana-Org": principal.org_id or "",
        }
        seen = await request(deps.app, Call("GET", fill(check, values), {}, None, False), headers)
        if not seen.is_success:
            raise refused(seen)

    async def address(svc: Ctx) -> dict[str, Any]:
        return {
            "status": "requires_human",
            "step": step,
            "page": _web(svc, path),
            "note": "Nothing was changed. The person does this step on the page.",
        }

    return await _run(deps, principal, "open_person_step", address)


async def run_action(
    action: Action, deps: ToolDeps, ctx: Context, values: dict[str, Any]
) -> dict[str, Any]:
    from pazira_api.mcp.tools import _run, _web

    given = {k: v for k, v in values.items() if v is not None}
    principal = await authorize(ctx, deps, scope=action.scope)
    call = prepare(action, given)
    page = ""
    if action.page and all(given.get(name) for name in PATH_PART.findall(action.page)):
        page = fill(action.page, given)
    headers = {
        "Authorization": f"Bearer {principal.token}",
        "X-Resana-Org": principal.org_id or "",
    }
    if action.check:
        seen = await request(
            deps.app, Call("GET", fill(action.check, given), {}, None, False), headers
        )
        if not seen.is_success:
            raise refused(seen)
        rows = seen.json().get("items", []) if action.among else []
        if action.among and given[action.among] not in {row.get("id") for row in rows}:
            raise ToolError("not-found", "Not found. Nothing was changed.")

    async def cleared(svc: Ctx) -> dict[str, Any] | None:
        if action.kind != "outward":
            return None
        if action.hr:
            svc.require_hr()
        return await gate(
            deps,
            principal,
            authority=Authority.OUTWARD,
            action=f"pazira.{action.name}",
            summary={"fa": action.asks[0], "en": action.asks[1]},
            review_url=_web(svc, page) if page else None,
        )

    waiting = await _run(deps, principal, action.name, cleared)
    if waiting is not None:
        return waiting
    res = await request(deps.app, call, headers, tag=await current_tag(deps.app, call, headers))
    if not res.is_success:
        raise refused(res)
    keep = frozenset(action.keep) | (frozenset() if action.kind == "read" else CHANGED)
    out = answered(res, call, given.get("rows_from"), lambda raw, rows: shown(raw, rows, keep))
    if action.kind != "read":
        out = {"status": "done", "action": action.name, "result": out}
        if action.undo:
            out["undo"] = action.undo
    if page and deps.settings is not None:
        out["page"] = f"{str(deps.settings.web_url).rstrip('/')}{page}"
    return out


def register(server: MCPServer[Any], deps: ToolDeps, action: Action) -> None:
    async def handler(ctx: Context, **values: Any) -> dict[str, Any]:
        return await run_action(action, deps, ctx, values)

    signature = inspect.Signature(
        [
            inspect.Parameter("ctx", inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation=Context),
            *(
                inspect.Parameter(
                    name, inspect.Parameter.KEYWORD_ONLY, annotation=kind, default=default
                )
                for name, (kind, default) in parameters(action).items()
            ),
        ],
        return_annotation=dict[str, Any],
    )
    handler.__name__ = action.name
    handler.__annotations__ = {
        **{p.name: p.annotation for p in signature.parameters.values()},
        "return": dict[str, Any],
    }
    handler.__dict__["__signature__"] = signature
    server.add_tool(handler, name=action.name, description=action.description)
