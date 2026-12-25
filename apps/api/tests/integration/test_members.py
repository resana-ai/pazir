"""People of the organisation by name, for choosing a manager, a buddy or the IT contact."""

from collections.abc import Callable
from typing import Any

import pytest

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_members_are_listed_by_name_without_contact_details(
    scenario: Any, as_user: Callable[..., Any]
) -> None:
    await scenario.setup_org()
    listed = await scenario.ok("GET", "/v1/members")
    items = listed["items"]
    assert items, "the organisation has people"
    names = [item["name"] for item in items]
    assert names == sorted(names, key=str.casefold)
    assert {scenario.uid("usr_hr"), scenario.uid("usr_manager")} <= {
        item["user_id"] for item in items
    }
    assert scenario.uid("usr_other") not in {item["user_id"] for item in items}
    for item in items:
        assert set(item) == {"user_id", "name", "role", "department", "title"}
        assert item["role"] in {"owner", "admin", "employee"}

    as_user("usr_manager")
    assert [i["user_id"] for i in (await scenario.ok("GET", "/v1/members"))["items"]] == [
        i["user_id"] for i in items
    ]


async def test_members_need_the_new_hires_scope_and_stay_inside_the_organisation(
    scenario: Any, as_user: Callable[..., Any], client: Any
) -> None:
    await scenario.setup_org()
    as_user("usr_hr", scopes=frozenset({"pazira.tasks:read"}))
    refused = await client.get("/v1/members")
    assert refused.status_code == 403

    as_user("usr_other", org="org_other")
    elsewhere = await client.get("/v1/members", headers={"X-Resana-Org": "org_other"})
    assert elsewhere.status_code == 200
    assert {i["user_id"] for i in elsewhere.json()["items"]} == {scenario.uid("usr_other")}
