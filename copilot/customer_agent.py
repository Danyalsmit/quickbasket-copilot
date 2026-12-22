"""Customer login, session context and ownership helpers for Feature 5.

This file starts with the customer list, login check and trusted session
helpers. The eight customer tools, instructions, agent builder and chat entry
point are added in later Feature 5 tasks.
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from copilot.store import normalize_order_id

CUSTOMER_TOOL_NAMES = [
    "search_help",
    "get_my_orders",
    "get_order",
    "find_products",
    "check_refund",
    "request_refund",
    "create_ticket",
    "check_my_tickets",
]


@dataclass
class CustomerContext:
    """Trusted logged-in customer identity passed to customer tools."""

    customer_id: str


def load_customers(
    path: str | Path = "data/customers.json",
) -> dict[str, dict[str, Any]]:
    """Load the customer list and return it keyed by customer ID."""
    rows = json.loads(Path(path).read_text(encoding="utf-8"))
    return {row["customer_id"]: row for row in rows}


def check_login(
    customers: dict[str, dict[str, Any]],
    customer_id: str,
    last4: str,
) -> bool:
    """Return True only when the customer ID exists and last4 matches its phone.

    The last 4 digits must be exactly four ASCII digits matching the last four
    digits of that customer's phone number. Any other customer ID or value
    (including 3-digit or 5-digit values) returns False.
    """
    if not isinstance(customer_id, str) or not isinstance(last4, str):
        return False
    if len(last4) != 4 or not last4.isascii() or not last4.isdigit():
        return False
    customer = customers.get(customer_id)
    if not isinstance(customer, dict):
        return False
    phone = customer.get("phone")
    if not isinstance(phone, str):
        return False
    digits = re.sub(r"\D", "", phone)
    return len(digits) >= 4 and digits[-4:] == last4


def _session_customer(
    customers: dict[str, dict[str, Any]],
    customer_id: str,
) -> dict[str, Any] | None:
    """Return one customer record for the trusted session ID, if present."""
    if not isinstance(customer_id, str):
        return None
    customer = customers.get(customer_id)
    return customer if isinstance(customer, dict) else None


def _customer_order_ids(customer: dict[str, Any]) -> set[str]:
    """Return this customer's order IDs in normalized QB-#### form."""
    raw_order_ids = customer.get("order_ids")
    if not isinstance(raw_order_ids, list):
        return set()
    order_ids: set[str] = set()
    for raw_order_id in raw_order_ids:
        if not isinstance(raw_order_id, str):
            continue
        normalized = normalize_order_id(raw_order_id)
        if normalized is not None:
            order_ids.add(normalized)
    return order_ids


def _owns_order(
    customers: dict[str, dict[str, Any]],
    customer_id: str,
    order_id: str,
) -> bool:
    """Return True only when order_id belongs to the trusted session customer."""
    customer = _session_customer(customers, customer_id)
    if customer is None or not isinstance(order_id, str):
        return False
    normalized = normalize_order_id(order_id)
    if normalized is None:
        return False
    return normalized in _customer_order_ids(customer)
