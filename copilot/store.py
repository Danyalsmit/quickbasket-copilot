"""Store tools for QuickBasket: order lookup, search, refunds and tickets."""

import json
import re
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
