"""Customer login, session context and tools for Feature 5.

This file contains the customer list, login check, trusted session helpers and
the eight customer tools. The instructions, agent builder and chat entry point
are added in the next Feature 5 task.
"""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from langchain.tools import ToolRuntime, tool
from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel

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
_REFUND_NOT_AVAILABLE_MESSAGE = (
    "Automatic refunds are not available yet. "
    "Please create a ticket for our team to help."
)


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


def _ordered_customer_order_ids(customer: dict[str, Any]) -> list[str]:
    """Return this customer's valid order IDs in file order without repeats."""
    raw_order_ids = customer.get("order_ids")
    if not isinstance(raw_order_ids, list):
        return []
    order_ids: list[str] = []
    seen: set[str] = set()
    for raw_order_id in raw_order_ids:
        if not isinstance(raw_order_id, str):
            continue
        normalized = normalize_order_id(raw_order_id)
        if normalized is not None and normalized not in seen:
            seen.add(normalized)
            order_ids.append(normalized)
    return order_ids


def _customer_order_ids(customer: dict[str, Any]) -> set[str]:
    """Return this customer's order IDs in normalized QB-#### form."""
    return set(_ordered_customer_order_ids(customer))


def _owned_order_id(
    customers: dict[str, dict[str, Any]],
    customer_id: str,
    order_id: str,
) -> str | None:
    """Return the normalized order ID when the session customer owns it."""
    customer = _session_customer(customers, customer_id)
    if customer is None or not isinstance(order_id, str):
        return None
    normalized = normalize_order_id(order_id)
    if normalized is None:
        return None
    if normalized not in _customer_order_ids(customer):
        return None
    return normalized


def _owns_order(
    customers: dict[str, dict[str, Any]],
    customer_id: str,
    order_id: str,
) -> bool:
    """Return True only when order_id belongs to the trusted session customer."""
    return _owned_order_id(customers, customer_id, order_id) is not None


def _runtime_customer_id(runtime: ToolRuntime[CustomerContext]) -> str:
    """Return the trusted customer ID from the tool runtime context only."""
    return runtime.context.customer_id


def _json_text(value: Any) -> str:
    """Return one tool result serialised as text for the model."""
    return json.dumps(value, ensure_ascii=False)


def _unknown_refund_result() -> dict[str, Any]:
    """Return the Phase 1 unknown-order refund check result."""
    return {
        "eligible": False,
        "amount": 0,
        "message": "Order not found.",
    }


class _NoArgs(BaseModel):
    """Input schema for customer tools that take no arguments."""


class _NoArgsRuntimeTool(StructuredTool):
    """No-input structured tool that still receives ToolRuntime."""

    def _to_args_and_kwargs(
        self,
        tool_input: str | dict[str, Any],
        tool_call_id: str | None,
    ) -> tuple[tuple[str, ...], dict[str, Any]]:
        """Keep injected runtime arguments for a no-input tool."""
        parsed = self._parse_input(tool_input, tool_call_id)
        if isinstance(parsed, dict):
            return (), parsed.copy()
        return super()._to_args_and_kwargs(tool_input, tool_call_id)


def _no_args_tool(func: Callable[..., Any]) -> BaseTool:
    """Build a no-input customer tool that still receives the trusted runtime."""
    return _NoArgsRuntimeTool.from_function(func=func, args_schema=_NoArgs)


class _SearchHelpArgs(BaseModel):
    """Input schema for the help search tool."""

    query: str


class _GetOrderArgs(BaseModel):
    """Input schema for the single-order lookup tool."""

    order_id: str


class _FindProductsArgs(BaseModel):
    """Input schema for the product search tool."""

    query: str


class _RefundArgs(BaseModel):
    """Input schema for refund check and request tools."""

    order_id: str
    sku: str
    reason: str


class _CreateTicketArgs(BaseModel):
    """Input schema for the customer ticket tool."""

    summary: str
    reason: str
    order_id: str | None = None


def _build_tools(
    store: Any,
    desk: Any,
    search: Any,
    customers: dict[str, dict[str, Any]],
) -> list[BaseTool]:
    """Build the eight session-bound customer tools for supplied parts."""

    @tool(args_schema=_SearchHelpArgs)
    def search_help(
        query: str,
        runtime: ToolRuntime[CustomerContext],
    ) -> str:
        """Search QuickBasket help pages and return the best matching sections.

        Use this tool for help questions about delivery, payment, refunds and
        other QuickBasket policies. The `query` input is the customer question
        or search text. Returns JSON with `found`, up to three `results`
        (text, source label, file and score) and `error`.
        """
        _runtime_customer_id(runtime)
        return _json_text(search.search(query))

    @_no_args_tool
    def get_my_orders(runtime: ToolRuntime[CustomerContext]) -> str:
        """List the logged-in customer's own QuickBasket orders as JSON.

        Use this tool when the customer asks about their orders. It needs no
        input and returns a list with each order's `order_id`, `placed_on`,
        `status` and `total`.
        """
        customer_id = _runtime_customer_id(runtime)
        customer = _session_customer(customers, customer_id)
        if customer is None:
            return _json_text([])
        summaries: list[dict[str, Any]] = []
        for normalized in _ordered_customer_order_ids(customer):
            order = store.get_order(normalized)
            if order is None:
                continue
            summaries.append(
                {
                    "order_id": order["order_id"],
                    "placed_on": order["placed_on"],
                    "status": order["status"],
                    "total": order["total"],
                }
            )
        return _json_text(summaries)

    @tool(args_schema=_GetOrderArgs)
    def get_order(
        order_id: str,
        runtime: ToolRuntime[CustomerContext],
    ) -> str:
        """Look up one order that belongs to the logged-in customer.

        Use this tool for details of the customer's own order such as items,
        dates, delivery fee or total. The `order_id` input is the order ID to
        look up, for example QB-1005. Returns the order as JSON, or exactly
        `No order found with ID X.` when it is not one of their orders.
        """
        customer_id = _runtime_customer_id(runtime)
        owned_id = _owned_order_id(customers, customer_id, order_id)
        if owned_id is None:
            return f"No order found with ID {order_id}."
        order = store.get_order(owned_id)
        if order is None:
            return f"No order found with ID {order_id}."
        return _json_text(order)

    @tool(args_schema=_FindProductsArgs)
    def find_products(
        query: str,
        runtime: ToolRuntime[CustomerContext],
    ) -> str:
        """Search QuickBasket products by name or SKU and return up to five.

        Use this tool when the customer asks what QuickBasket sells, whether
        an item is in stock or what it costs. The `query` input is the search
        text; an empty or blank query returns no products. Returns JSON with
        SKU, name, category, price and stock status.
        """
        _runtime_customer_id(runtime)
        return _json_text(store.find_products(query))

    @tool(args_schema=_RefundArgs)
    def check_refund(
        order_id: str,
        sku: str,
        reason: str,
        runtime: ToolRuntime[CustomerContext],
    ) -> str:
        """Check refund eligibility for one item on the customer's own order.

        Use this tool before promising a refund. The `order_id` input is the
        customer's order, `sku` is the product SKU on that order, and `reason`
        is the refund reason such as damaged, wrong_item, missing, expired,
        not_working or changed_mind. Returns JSON with `eligible`, `amount`
        and `message`; another customer's order looks like an unknown order.
        """
        customer_id = _runtime_customer_id(runtime)
        owned_id = _owned_order_id(customers, customer_id, order_id)
        if owned_id is None:
            return _json_text(_unknown_refund_result())
        return _json_text(store.check_refund(owned_id, sku, reason))

    @tool(args_schema=_RefundArgs)
    def request_refund(
        order_id: str,
        sku: str,
        reason: str,
        runtime: ToolRuntime[CustomerContext],
    ) -> str:
        """Request a refund for one item on the customer's own order.

        Use this tool when the customer asks for a refund and the order, item
        and reason are known. The `order_id` input is the customer's order,
        `sku` is the product SKU on that order, and `reason` is the refund
        reason such as damaged, wrong_item, missing, expired, not_working or
        changed_mind. Returns JSON with `result` and either `message` or the
        refund details.
        """
        customer_id = _runtime_customer_id(runtime)
        owned_id = _owned_order_id(customers, customer_id, order_id)
        if owned_id is None:
            check = _unknown_refund_result()
        else:
            check = store.check_refund(owned_id, sku, reason)
        if check.get("eligible") is True:
            return _json_text(
                {"result": "refused", "message": _REFUND_NOT_AVAILABLE_MESSAGE}
            )
        return _json_text(
            {
                "result": "refused",
                "message": str(check.get("message", "Order not found.")),
            }
        )

    @tool(args_schema=_CreateTicketArgs)
    def create_ticket(
        runtime: ToolRuntime[CustomerContext],
        summary: str,
        reason: str,
        order_id: str | None = None,
    ) -> str:
        """Create a support ticket for the logged-in customer's problem.

        Use this tool when the customer needs staff help or a ticket. The
        `summary` input is a short description of the issue; `reason` is one
        of not_found, asked_for_human, safety or legal; and `order_id` is an
        optional related order ID that must belong to this customer. Returns
        the ticket desk result as JSON.
        """
        customer_id = _runtime_customer_id(runtime)
        normalized_order_id: str | None = None
        if order_id is not None:
            normalized_order_id = _owned_order_id(
                customers,
                customer_id,
                order_id,
            )
            if normalized_order_id is None:
                return _json_text({"ok": False, "error": "Order not found."})
        result = desk.create(
            customer_id,
            reason,
            summary,
            category="other",
            priority=None,
            order_id=normalized_order_id,
            refund=None,
        )
        return _json_text(result)

    @_no_args_tool
    def check_my_tickets(runtime: ToolRuntime[CustomerContext]) -> str:
        """List only the logged-in customer's own support tickets as JSON.

        Use this tool when the customer asks about their tickets. It needs no
        input and returns each ticket's `ticket_id`, `status`, `summary`,
        `order_id` and `staff_reply`.
        """
        customer_id = _runtime_customer_id(runtime)
        return _json_text(desk.for_customer(customer_id))

    return [
        search_help,
        get_my_orders,
        get_order,
        find_products,
        check_refund,
        request_refund,
        create_ticket,
        check_my_tickets,
    ]
