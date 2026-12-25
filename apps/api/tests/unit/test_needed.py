from pydantic import BaseModel, Field

from pazira_api.mcp.needed import decides, left_out


class Delivery(BaseModel):
    title: str
    enabled: bool = False
    delay: int = 0
    channels: list[str] = Field(default_factory=list)


def test_a_replacement_requires_explicit_empty_choices() -> None:
    assert all(decides(info, "PUT", "write") for info in Delivery.model_fields.values())
    body = {"title": "Reminder"}
    missing = left_out(Delivery, body, "PUT", "write")
    assert all(name in missing for name in ("enabled", "delay", "channels"))
    assert not left_out(
        Delivery, {**body, "enabled": False, "delay": 0, "channels": []}, "PUT", "write"
    )


def test_critical_and_outward_actions_do_not_invent_send_choices() -> None:
    for kind in ("outward", "critical"):
        missing = left_out(Delivery, {"title": "Notice"}, "POST", kind)
        assert "enabled" in missing
        assert "delay" in missing
        assert not left_out(Delivery, {"delay": 0}, "POST", kind, known={"enabled"})
    assert not left_out(Delivery, {"title": "New title"}, "PATCH", "write")
