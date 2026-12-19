"""Store tools for QuickBasket: order lookup, search, refunds and tickets."""

import json
import re
from datetime import date
from pathlib import Path
from typing import Any

from copilot.config import store_today
from copilot.safety import mask_phone, mask_pii


def normalize_order_id(text: str) -> str | None:
    """Turn a typed order ID into the canonical form like 'QB-1001'.

    Accepts any capitalisation, a missing dash, a space or dash between QB and
    the four digits, a leading '#', and spaces around the text. Returns None
    when the text is not QB followed by exactly four digits.
    """
    if not isinstance(text, str):
        return None
    cleaned = text.strip()
    match = re.fullmatch(r"#?qb[ -]?(\d{4})", cleaned, re.IGNORECASE)
    if match is None:
        return None
    return f"QB-{match.group(1)}"


def _normalize_reason(reason: str) -> str:
    """Normalise a refund reason: trim, lowercase, spaces/dashes to underscore."""
    if not isinstance(reason, str):
        return ""
    cleaned = reason.strip().lower()
    return re.sub(r"[ -]+", "_", cleaned)


class Store:
    """A QuickBasket store with its own loaded data, tickets and refunds."""

    def __init__(self, data_dir: str = "data", today: str | None = None) -> None:
        """Load the store data read-only and create its own empty state.

        `today` is the store's date as text like '2026-12-21'. When it is None
        the date comes from config.store_today().
        """
        self.data_dir = Path(data_dir)
        self.today = today if today is not None else store_today()

        orders = self._load_json("orders.json")
        self._orders_by_id: dict[str, dict[str, Any]] = {
            order["order_id"]: order for order in orders
        }
        self._products: list[dict[str, Any]] = self._load_json("products.json")
        self._products_by_sku: dict[str, dict[str, Any]] = {
            product["sku"].upper(): product for product in self._products
        }

        self.tickets: list[dict[str, Any]] = []
        self.refunds: list[dict[str, Any]] = []
        self.refunded_lines: set[str] = set()
        self.next_ticket_number = 1
        self.next_refund_number = 1

    def _load_json(self, filename: str) -> list[dict[str, Any]]:
        """Read one JSON data file from this store's folder without changing it."""
        path = self.data_dir / filename
        return json.loads(path.read_text(encoding="utf-8"))

    def get_order(self, order_id: str) -> dict[str, Any] | None:
        """Look up an order in any accepted order ID form, with private data masked.

        Returns the order with its masked phone and note, item names and
        categories from the product list, and line totals, or None when the
        order ID is invalid or unknown.
        """
        normalized = normalize_order_id(order_id)
        if normalized is None:
            return None
        order = self._orders_by_id.get(normalized)
        if order is None:
            return None

        items: list[dict[str, Any]] = []
        for item in order["items"]:
            product = self._products_by_sku.get(item["sku"].upper(), {})
            qty = item["qty"]
            price = item["price"]
            items.append(
                {
                    "sku": item["sku"],
                    "name": product.get("name", ""),
                    "category": product.get("category", ""),
                    "qty": qty,
                    "price": price,
                    "line_total": qty * price,
                }
            )

        return {
            "order_id": order["order_id"],
            "customer_name": order["customer_name"],
            "phone": mask_phone(order["phone"]),
            "area": order["area"],
            "note": mask_pii(order["note"]),
            "status": order["status"],
            "placed_on": order["placed_on"],
            "delivered_on": order["delivered_on"],
            "items": items,
            "delivery_fee": order["delivery_fee"],
            "total": order["total"],
        }

    def find_products(self, query: str) -> list[dict[str, Any]]:
        """Find up to 5 products whose name or SKU contains the query.

        Matching ignores capitals and does not look at category. Results come
        in the order they appear in the products file. An empty or blank
        query returns an empty list.
        """
        if not isinstance(query, str):
            return []
        needle = query.strip().lower()
        if not needle:
            return []

        matches: list[dict[str, Any]] = []
        for product in self._products:
            if (
                needle in product["name"].lower()
                or needle in product["sku"].lower()
            ):
                matches.append(
                    {
                        "sku": product["sku"],
                        "name": product["name"],
                        "category": product["category"],
                        "price": product["price"],
                        "in_stock": product["in_stock"],
                    }
                )
                if len(matches) == 5:
                    break
        return matches

    def check_refund(
        self, order_id: str, sku: str, reason: str
    ) -> dict[str, Any]:
        """Check whether one item line can be refunded and for how much.

        Refunds need a delivered order, a SKU on that order (case-insensitive)
        that has not already been refunded, an allowed reason fitting the
        product category, a check within the delivery-day limit (fresh 1 day,
        others 7; delivery day is day 0, and today before delivery is refused),
        and return quantity times the order line price (never the delivery
        fee). Returns {'eligible': bool, 'amount': int, 'message': str};
        amount is 0 when not eligible.
        """
        normalized = normalize_order_id(order_id)
        order = self._orders_by_id.get(normalized) if normalized else None
        if order is None:
            return {
                "eligible": False,
                "amount": 0,
                "message": "Order not found.",
            }
        if order["status"] != "delivered":
            return {
                "eligible": False,
                "amount": 0,
                "message": "Refunds are only allowed for delivered orders.",
            }

        wanted_sku = sku.strip().upper() if isinstance(sku, str) else ""
        line = next(
            (
                item
                for item in order["items"]
                if item["sku"].strip().upper() == wanted_sku
            ),
            None,
        )
        if line is None or not wanted_sku:
            return {
                "eligible": False,
                "amount": 0,
                "message": "That item is not on this order.",
            }

        line_key = f"{order['order_id']}|{line['sku'].strip().upper()}"
        if line_key in self.refunded_lines:
            return {
                "eligible": False,
                "amount": 0,
                "message": "This item has already been refunded.",
            }

        normalized_reason = _normalize_reason(reason)
        category_rules: dict[str, set[str]] = {
            "damaged": {"fresh", "grocery", "household", "electronics"},
            "wrong_item": {"fresh", "grocery", "household", "electronics"},
            "missing": {"fresh", "grocery", "household", "electronics"},
            "expired": {"fresh", "grocery"},
            "not_working": {"electronics"},
            "changed_mind": {"grocery", "household"},
        }
        if normalized_reason not in category_rules:
            return {
                "eligible": False,
                "amount": 0,
                "message": "That refund reason is not allowed.",
            }

        product = self._products_by_sku.get(line["sku"].strip().upper(), {})
        category = product.get("category", "")
        if category not in category_rules[normalized_reason]:
            return {
                "eligible": False,
                "amount": 0,
                "message": "That reason does not fit this product category.",
            }

        delivered_on = order.get("delivered_on")
        if not delivered_on:
            return {
                "eligible": False,
                "amount": 0,
                "message": "This order has no delivery date.",
            }
        try:
            checked_on = date.fromisoformat(self.today)
            delivered_date = date.fromisoformat(delivered_on)
        except ValueError:
            return {
                "eligible": False,
                "amount": 0,
                "message": "The delivery date is invalid.",
            }
        days_since_delivery = (checked_on - delivered_date).days
        if days_since_delivery < 0:
            return {
                "eligible": False,
                "amount": 0,
                "message": "This order is not delivered yet.",
            }
        limit_days = 1 if category == "fresh" else 7
        if days_since_delivery > limit_days:
            return {
                "eligible": False,
                "amount": 0,
                "message": "The refund time limit has passed.",
            }

        amount = line["qty"] * line["price"]
        return {
            "eligible": True,
            "amount": amount,
            "message": "Refund is eligible.",
        }

    def issue_refund(
        self, order_id: str, sku: str, reason: str
    ) -> dict[str, Any]:
        """Re-check all refund rules, then record a numbered refund if eligible.

        Returns {'ok': True, 'refund_id': 'RF-0001', 'amount': int} on success
        or {'ok': False, 'error': str} when refused. A refused attempt uses no
        number and changes nothing. Each order plus SKU line can be refunded
        only once.
        """
        check = self.check_refund(order_id, sku, reason)
        if not check["eligible"]:
            return {"ok": False, "error": check["message"]}

        normalized_order_id = normalize_order_id(order_id)
        order = self._orders_by_id.get(normalized_order_id) if normalized_order_id else None
        if order is None:
            return {"ok": False, "error": "Order not found."}

        wanted_sku = sku.strip().upper() if isinstance(sku, str) else ""
        line = next(
            (
                item
                for item in order["items"]
                if item["sku"].strip().upper() == wanted_sku
            ),
            None,
        )
        if line is None:
            return {"ok": False, "error": "That item is not on this order."}

        line_key = f"{order['order_id']}|{line['sku'].strip().upper()}"
        if line_key in self.refunded_lines:
            return {"ok": False, "error": "This item has already been refunded."}

        refund_id = f"RF-{self.next_refund_number:04d}"
        refund = {
            "refund_id": refund_id,
            "order_id": order["order_id"],
            "sku": line["sku"].strip(),
            "reason": _normalize_reason(reason),
            "amount": check["amount"],
        }
        self.refunds.append(refund)
        self.refunded_lines.add(line_key)
        self.next_refund_number += 1
        return {"ok": True, "refund_id": refund_id, "amount": check["amount"]}

    def list_refunds(self) -> list[dict[str, Any]]:
        """Return all successful refunds in creation order."""
        return [dict(refund) for refund in self.refunds]

    def create_ticket(
        self,
        summary: str,
        category: str,
        priority: str,
        order_id: str | None = None,
    ) -> dict[str, Any]:
        """Create a numbered support ticket after validating every field.

        The summary must be 1 to 200 characters and not whitespace-only.
        Category must be one of order_status, refund, delivery_problem,
        product_question, complaint or other. Priority must be one of low,
        normal, high or urgent (both exact lowercase). An optional order ID
        must be a valid order ID of an existing order. Returns
        {'ok': True, 'ticket_id': 'T-0001'} or {'ok': False, 'error': str}.
        A refused ticket uses no number and changes nothing.
        """
        if not isinstance(summary, str) or not summary.strip():
            return {"ok": False, "error": "Ticket summary cannot be empty."}
        if len(summary) > 200:
            return {
                "ok": False,
                "error": "Ticket summary must be 1 to 200 characters.",
            }

        categories = {
            "order_status",
            "refund",
            "delivery_problem",
            "product_question",
            "complaint",
            "other",
        }
        if category not in categories:
            return {"ok": False, "error": "Unknown ticket category."}

        priorities = {"low", "normal", "high", "urgent"}
        if priority not in priorities:
            return {"ok": False, "error": "Unknown ticket priority."}

        normalized_order_id: str | None = None
        if order_id is not None:
            normalized_order_id = normalize_order_id(order_id)
            if (
                normalized_order_id is None
                or normalized_order_id not in self._orders_by_id
            ):
                return {
                    "ok": False,
                    "error": "Ticket order ID is invalid or not found.",
                }

        ticket_id = f"T-{self.next_ticket_number:04d}"
        self.tickets.append(
            {
                "ticket_id": ticket_id,
                "summary": summary,
                "category": category,
                "priority": priority,
                "order_id": normalized_order_id,
            }
        )
        self.next_ticket_number += 1
        return {"ok": True, "ticket_id": ticket_id}

    def list_tickets(self) -> list[dict[str, Any]]:
        """Return all tickets in creation order."""
        return [dict(ticket) for ticket in self.tickets]
