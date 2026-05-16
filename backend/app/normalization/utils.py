from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any


def parse_datetime(value: str | None) -> datetime:
    if not value:
        return datetime.now(UTC)
    normalized = value.replace("Z", "+00:00")
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed


def parse_date(value: str | None) -> date:
    if not value:
        return datetime.now(UTC).date()
    return date.fromisoformat(value[:10])


def money(value: Any) -> Decimal:
    if value is None or value == "":
        return Decimal("0")
    return Decimal(str(value))


def shop_money(node: dict[str, Any] | None) -> tuple[Decimal, str]:
    if not node:
        return Decimal("0"), "INR"
    amount = node.get("shopMoney", {}).get("amount", "0")
    currency = node.get("shopMoney", {}).get("currencyCode", "INR")
    return money(amount), currency


def first_action_value(actions: list[dict[str, Any]] | None, action_type: str) -> Decimal:
    for item in actions or []:
        if item.get("action_type") == action_type:
            return money(item.get("value"))
    return Decimal("0")

