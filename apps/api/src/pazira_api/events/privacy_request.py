from typing import Any

from pazira_api.platform.paths import segment


def request_id(data: dict[str, Any]) -> str | None:
    if data.get("product", "pazira") != "pazira":
        return None
    if "products" in data:
        products = data["products"]
        if (
            not isinstance(products, list)
            or "pazira" not in products
            or not all(isinstance(item, str) and item.strip() for item in products)
        ):
            return None
    receipt = data.get("dsr_id")
    if (
        not isinstance(receipt, str)
        or len(receipt) > 80
        or segment(receipt) is None
        or receipt.startswith("user-deleted:")
    ):
        raise ValueError("Invalid data request identifier")
    if data.get("kind") not in ("access", "delete"):
        raise ValueError("Invalid data request kind")
    match data.get("subject"):
        case dict() as subject:
            user = subject.get("user_id")
        case _:
            raise ValueError("Invalid data request subject")
    if user is not None and (not isinstance(user, str) or segment(user) is None or len(user) > 80):
        raise ValueError("Invalid data request user")
    for field in ("emails", "phones"):
        values = subject.get(field, [])
        if not isinstance(values, list) or not all(
            isinstance(value, str) and value.strip() for value in values
        ):
            raise ValueError("Invalid data request contacts")
    return receipt
