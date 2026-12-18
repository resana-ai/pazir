from collections.abc import Collection, Mapping
from typing import Any

from pydantic import BaseModel
from pydantic.fields import FieldInfo

NOTHING: tuple[Any, ...] = (None, [], {}, "")


def decides(info: FieldInfo, method: str, kind: str) -> bool:
    """Whether the caller must say this value: a PUT replaces the whole part, and what reaches
    other people or cannot be taken back never goes out with a value nobody saw."""
    if info.is_required() or method == "PUT":
        return True
    if kind not in ("outward", "critical"):
        return False
    return info.get_default(call_default_factory=True) not in NOTHING


def left_out(
    model: type[BaseModel],
    given: Mapping[str, Any],
    method: str,
    kind: str,
    known: Collection[str] = (),
) -> str:
    """The sentence for a call that leaves such a value out, or nothing."""
    names = [
        name
        for name, info in model.model_fields.items()
        if name not in given
        and name not in known
        and not info.is_required()
        and decides(info, method, kind)
    ]
    if not names:
        return ""
    return f"Nothing was changed. Say these values too: {', '.join(names)}."
