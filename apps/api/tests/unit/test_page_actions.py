"""The tools that follow a page action: the caller's right, another organisation's record, a yes
before anything goes out, and what an answer holds. The routes are a stand-in here; their own rules
are tested with the routes."""

import inspect
from types import SimpleNamespace
from typing import Any, cast

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from pazira_api.mcp import ToolDeps, ToolError, arrived, tools
from pazira_api.mcp import actions as page_actions
from pazira_api.mcp.actions import PATH_PART, api_routes, prepare, run_action
from pazira_api.mcp.catalog import ACTIONS, STEPS

pytestmark = pytest.mark.anyio
OURS = {"nh_1", "ctr_1", "eq_1", "agi_1", "ctpl_1", "otpl_1"}


class Pazira:
    """The routes, for records of one organisation, and Core's answers about rights and policy."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, Any, dict[str, str]]] = []
        self.asked: list[dict[str, Any]] = []
        self.checked: list[dict[str, Any]] = []
        self.decision, self.member, self.hr = "approval", True, True
        self.app = FastAPI()
        self.app.add_api_route(
            "/{path:path}", self.answer, methods=["GET", "POST", "PUT", "PATCH", "DELETE"]
        )

    async def answer(self, path: str, request: Request) -> JSONResponse:
        body = await request.json() if await request.body() else None
        self.calls.append((request.method, path, body, dict(request.headers)))
        ids = [part for part in path.split("/") if "_" in part]
        if set(ids) - OURS:
            return JSONResponse({"type": "/problems/not-found", "title": "Not found"}, 404)
        row = {
            "id": ids[-1] if ids else "x",
            "status": "active",
            "display_name": "نیلوفر رضایی",
            "mobile": "09121112233",
            "items": [{"id": "eq_1", "kind": "laptop"}, {"id": "agi_1"}],
        }
        return JSONResponse(row, headers={"ETag": '"3"'})

    async def authz_check(self, **_: Any) -> bool:
        return self.member

    async def policy_check(self, **asked: Any) -> str:
        self.checked.append(asked)
        return self.decision

    async def request_approval(self, **asked: Any) -> str:
        self.asked.append(asked)
        return "apv_1"

    def changes(self) -> list[tuple[str, str]]:
        return [(method, path) for method, path, _, _ in self.calls if method != "GET"]


@pytest.fixture
def pazira(monkeypatch: pytest.MonkeyPatch) -> Pazira:
    found = Pazira()

    async def claims(token: str) -> dict[str, Any]:
        return {"sub": "usr_1", "scope": token, "act": {"agent": "resana.copilot", "run": "run_1"}}

    async def work(deps: Any, principal: Any, tool: str, step: Any) -> Any:
        def require_hr() -> None:
            if not found.hr:
                raise ToolError("forbidden", "Not allowed")

        web = SimpleNamespace(web_url="https://pazira.test")
        return await step(SimpleNamespace(settings=web, require_hr=require_hr))

    monkeypatch.setattr("pazira_api.mcp.decode_token", claims)
    monkeypatch.setattr(tools, "_run", work)
    return found


async def call(pazira: Pazira, name: str, scope: str | None = None, **values: Any) -> Any:
    action = ACTIONS[name]
    deps = ToolDeps(sessionmaker=cast(Any, None), platform=cast(Any, pazira))
    deps.app = pazira.app
    headers = {
        "authorization": f"Bearer {action.scope if scope is None else scope}",
        "x-resana-org": "org_1",
    }
    ctx = SimpleNamespace(request_context=SimpleNamespace(request=SimpleNamespace(headers=headers)))
    token = arrived.set(values)
    try:
        return await run_action(action, deps, cast(Any, ctx), values)
    finally:
        arrived.reset(token)


async def test_the_right_and_the_membership_are_checked_before_any_route(pazira: Pazira) -> None:
    with pytest.raises(ToolError, match="Missing scope"):
        await call(pazira, "update_new_hire", "pazira.new_hires:read", new_hire_id="nh_1")
    pazira.member = False
    with pytest.raises(ToolError, match="Not allowed"):
        await call(pazira, "get_new_hire_timeline", new_hire_id="nh_1")
    assert pazira.calls == []


async def test_a_change_uses_the_callers_token_and_the_current_version(pazira: Pazira) -> None:
    done = await call(pazira, "update_new_hire", new_hire_id="nh_1", department="Finance")
    assert done["status"] == "done"
    method, path, body, headers = pazira.calls[-1]
    assert (method, path, body) == ("PATCH", "v1/new-hires/nh_1", {"department": "Finance"})
    assert headers["authorization"] == "Bearer pazira.new_hires:write"
    assert headers["x-resana-org"] == "org_1"
    assert headers["if-match"] == '"3"'
    assert "0912" not in str(done)


async def test_a_field_that_only_the_page_changes_is_refused(pazira: Pazira) -> None:
    action = ACTIONS["update_new_hire"]
    assert not set(action.omit) & set(page_actions.parameters(action))
    call_ = prepare(action, {"new_hire_id": "nh_1", "mobile": "09121112233", "title": "x"})
    assert "mobile" not in call_.body


async def test_a_record_of_another_organisation_is_refused(pazira: Pazira) -> None:
    with pytest.raises(ToolError, match="Not found"):
        await call(pazira, "get_new_hire_timeline", new_hire_id="nh_9")
    with pytest.raises(ToolError, match="Not found"):
        await call(pazira, "update_new_hire", new_hire_id="nh_9", department="Finance")
    with pytest.raises(ToolError, match="Not found"):
        await call(pazira, "remind_contract_signer", contract_id="ctr_9")
    with pytest.raises(ToolError, match="Not found"):
        await call(pazira, "update_equipment", new_hire_id="nh_1", item_id="eq_9")
    assert pazira.changes() == []
    assert pazira.asked == [], "nobody is asked about a record that is not theirs"


async def test_an_outward_action_waits_and_goes_out_after_the_yes(pazira: Pazira) -> None:
    held = await call(pazira, "remind_contract_signer", contract_id="ctr_1")
    assert held == {"status": "pending_approval", "approval_id": "apv_1"}
    assert pazira.changes() == []
    assert pazira.checked[0]["arguments"] == {"contract_id": "ctr_1"}
    assert pazira.checked[0]["run_id"] == "run_1"
    assert pazira.asked[0]["payload"] == {"contract_id": "ctr_1"}
    assert set(pazira.asked[0]["summary"]) == {"fa", "en"}
    pazira.decision = "allow"
    done = await call(pazira, "remind_contract_signer", contract_id="ctr_1")
    assert done["status"] == "done"
    assert pazira.changes() == [("POST", "v1/contracts/ctr_1/remind")]


async def test_a_refused_policy_or_a_colleague_without_the_role_changes_nothing(
    pazira: Pazira,
) -> None:
    pazira.decision = "deny"
    with pytest.raises(ToolError, match="autonomy"):
        await call(pazira, "remind_contract_signer", contract_id="ctr_1")
    pazira.decision, pazira.hr = "allow", False
    with pytest.raises(ToolError, match="Not allowed"):
        await call(pazira, "remind_contract_signer", contract_id="ctr_1")
    assert pazira.changes() == []


def test_a_replacing_change_asks_for_every_value() -> None:
    """A value left out would silently go back to its default."""
    fields = page_actions.parameters(ACTIONS["set_reminders"])
    assert "quiet_hours" in fields
    assert "escalate_after_days" in fields
    empty = inspect.Parameter.empty
    assert all(default is empty for _, default in fields.values())


def test_every_action_can_be_called_and_a_version_can_be_read() -> None:
    routes = api_routes()
    for action in ACTIONS.values():
        assert action.route in routes, action.name
        assert not action.check or f"GET {action.check}" in routes, action.name
        names = page_actions.parameters(action)
        assert set(PATH_PART.findall(action.page)) <= set(names), action.name
        if "if_match" in inspect.signature(routes[action.route].endpoint).parameters:
            assert "GET " + action.route.split(" ", 1)[1] in routes, action.name
    for page, check in STEPS.values():
        assert page.startswith("/")
        assert not check or "GET " + check.replace("record_id", "x") in {
            PATH_PART.sub("{x}", route) for route in routes
        }
