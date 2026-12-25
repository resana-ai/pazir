"""The previous Core's hire events (``PAZIRA_LEGACY_HIRE_EVENTS``): the hire each one names."""

from typing import Any

import pytest

from pazira_api.events import legacy

pytestmark = pytest.mark.anyio


async def test_the_previous_cores_events_name_their_hire_in_their_own_fields(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Kadr says ``application_id``, Niroo ``candidate_id`` of a status change to ``hired``, Fori a
    batch of ``candidate_ids``; each is one hire to read from Core, for the envelope's organisation.
    """
    asked: list[tuple[str, str, str]] = []

    async def draft(_: Any, __: Any, org: str, product: str, ref: str) -> None:
        asked.append((org, product, ref))

    monkeypatch.setattr(legacy, "_draft_from_product", draft)
    handlers: Any = legacy  # the session and the runtime only reach the drafting stand-in

    def event(type_: str, data: dict[str, Any], tenant: str | None = "org_1") -> dict[str, Any]:
        return {"type": type_, "tenantid": tenant, "data": data}

    await handlers.on_kadr_hired(
        None, None, event("kadr.candidate.hired", {"application_id": "a1"})
    )
    status = "niroo.candidate.status_changed"
    await handlers.on_niroo_status(
        None, None, event(status, {"to": "interview", "candidate_id": "c0"})
    )
    await handlers.on_niroo_status(None, None, event(status, {"to": "hired", "candidate_id": "c1"}))
    await handlers.on_fori_hired(
        None, None, event("fori.candidate.hired", {"candidate_ids": ["f1", "f2"]})
    )
    older = {"type": "fori.candidate.hired", "data": {"tenant_id": "org_2", "application_id": "f3"}}
    await handlers.on_fori_hired(None, None, older)
    await handlers.on_kadr_hired(
        None, None, event("kadr.candidate.hired", {"application_id": "x"}, tenant=None)
    )
    assert asked == [
        ("org_1", "kadr", "a1"),
        ("org_1", "niroo", "c1"),
        ("org_1", "fori", "f1"),
        ("org_1", "fori", "f2"),
        ("org_2", "fori", "f3"),
    ]
