"""Ticket desk storage for Feature 6 (Task 5 core).

``TicketDesk`` stores tickets in the shared SQLite database described in the
Feature 6 plan. This task implements only the storage core: creation,
validation, reading, customer-safe listing and the staff open queue. Duplicate
reuse, status changes, handover detection, triage and refund decisions are
added by later tasks.
"""

import sqlite3
from typing import Any

from copilot.safety import mask_pii
from copilot.store import (
    _Database,
    _allocate_counter,
    _now_iso,
    normalize_order_id,
)

REASONS = {
    "not_found": "normal",
    "asked_for_human": "normal",
    "refund_review": "high",
    "safety": "urgent",
    "legal": "high",
    "chat_flagged": "high",
    "tool_error": "normal",
}

_CATEGORIES = {
    "order_status",
    "refund",
    "delivery_problem",
    "product_question",
    "complaint",
    "other",
}
_PRIORITY_RANK = {
    "low": 0,
    "normal": 1,
    "high": 2,
    "urgent": 3,
}
_TICKET_FIELDS = (
    "ticket_id",
    "customer_id",
    "order_id",
    "category",
    "priority",
    "status",
    "reason",
    "summary",
    "chat_summary",
    "created_at",
    "updated_at",
    "staff_reply",
    "internal_note",
    "refund_sku",
    "refund_amount",
    "refund_reason",
)
_PUBLIC_FIELDS = ("ticket_id", "status", "summary", "order_id", "staff_reply")


def _ticket_from_row(row: sqlite3.Row) -> dict[str, Any]:
    """Return one stored ticket with every documented T2 field."""
    return {field: row[field] for field in _TICKET_FIELDS}


class TicketDesk:
    """SQLite-backed ticket desk with per-instance state and no default log."""

    def __init__(self, db_path: str = ":memory:") -> None:
        """Open the shared database and start with no log path set."""
        self.db_path = db_path
        self.log_path: str | None = None
        self._db = _Database(str(db_path))

    def create(
        self,
        customer_id: str,
        reason: str,
        summary: str,
        category: str = "other",
        priority: str | None = None,
        order_id: str | None = None,
        chat_summary: str = "",
        refund: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Create and save one new ticket with validated fields.

        The reason must be one of the documented reasons. The stored priority
        is the higher of the reason's default priority and the supplied one.
        Summaries must be 1 to 200 characters and not whitespace-only. Returns
        {'ok': True, 'ticket_id', 'status', 'existing': False}, or
        {'ok': False, 'error': str} without using a ticket number.
        """
        if not isinstance(customer_id, str) or not customer_id.strip():
            return {"ok": False, "error": "Ticket customer ID cannot be empty."}
        if reason not in REASONS:
            return {"ok": False, "error": "Unknown ticket reason."}
        if not isinstance(summary, str) or not summary.strip():
            return {"ok": False, "error": "Ticket summary cannot be empty."}
        if len(summary) > 200:
            return {
                "ok": False,
                "error": "Ticket summary must be 1 to 200 characters.",
            }
        if category not in _CATEGORIES:
            return {"ok": False, "error": "Unknown ticket category."}

        if priority is None:
            stored_priority = REASONS[reason]
        else:
            if priority not in _PRIORITY_RANK:
                return {"ok": False, "error": "Unknown ticket priority."}
            stored_priority = (
                priority
                if _PRIORITY_RANK[priority] >= _PRIORITY_RANK[REASONS[reason]]
                else REASONS[reason]
            )

        normalized_order_id: str | None = None
        if order_id is not None:
            normalized_order_id = normalize_order_id(order_id)
            if normalized_order_id is None:
                return {"ok": False, "error": "Ticket order ID is invalid."}

        if chat_summary is None:
            chat_summary = ""
        if not isinstance(chat_summary, str):
            return {"ok": False, "error": "Chat summary must be text."}
        stored_chat_summary = mask_pii(chat_summary)[:500]

        refund_sku: str | None = None
        refund_amount: int | None = None
        refund_reason: str | None = None
        if refund is not None:
            if not isinstance(refund, dict):
                return {"ok": False, "error": "Refund details are invalid."}
            raw_sku = refund.get("sku")
            raw_amount = refund.get("amount")
            raw_reason = refund.get("refund_reason")
            if not isinstance(raw_sku, str) or not raw_sku.strip():
                return {"ok": False, "error": "Refund SKU is required."}
            if (
                not isinstance(raw_amount, int)
                or isinstance(raw_amount, bool)
                or raw_amount <= 0
            ):
                return {"ok": False, "error": "Refund amount is invalid."}
            if not isinstance(raw_reason, str) or not raw_reason.strip():
                return {"ok": False, "error": "Refund reason is required."}
            refund_sku = raw_sku.strip()
            refund_amount = raw_amount
            refund_reason = raw_reason.strip()

        with self._db.write_transaction() as connection:
            number = _allocate_counter(connection, "next_ticket_number")
            ticket_id = f"T-{number:04d}"
            now = _now_iso()
            connection.execute(
                "INSERT INTO tickets("
                "ticket_id, customer_id, order_id, category, priority, "
                "status, reason, summary, chat_summary, created_at, "
                "updated_at, staff_reply, internal_note, refund_sku, "
                "refund_amount, refund_reason"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    ticket_id,
                    customer_id,
                    normalized_order_id,
                    category,
                    stored_priority,
                    "open",
                    reason,
                    summary,
                    stored_chat_summary,
                    now,
                    now,
                    None,
                    None,
                    refund_sku,
                    refund_amount,
                    refund_reason,
                ),
            )
        return {
            "ok": True,
            "ticket_id": ticket_id,
            "status": "open",
            "existing": False,
        }

    def get(self, ticket_id: str) -> dict[str, Any] | None:
        """Return every documented T2 field for one ticket, or None."""
        with self._db.connection() as connection:
            row = connection.execute(
                "SELECT "
                + ", ".join(_TICKET_FIELDS)
                + " FROM tickets WHERE ticket_id = ?",
                (ticket_id,),
            ).fetchone()
        if row is None:
            return None
        return _ticket_from_row(row)

    def for_customer(self, customer_id: str) -> list[dict[str, Any]]:
        """Return only this customer's five visible ticket fields."""
        with self._db.connection() as connection:
            rows = connection.execute(
                "SELECT ticket_id, status, summary, order_id, staff_reply "
                "FROM tickets WHERE customer_id = ? ORDER BY rowid",
                (customer_id,),
            ).fetchall()
        return [
            {field: row[field] for field in _PUBLIC_FIELDS} for row in rows
        ]

    def open_tickets(self) -> list[dict[str, Any]]:
        """Return tickets not resolved or closed, urgent then oldest first."""
        columns = ", ".join(_TICKET_FIELDS)
        with self._db.connection() as connection:
            rows = connection.execute(
                f"SELECT {columns} FROM tickets "
                "WHERE status NOT IN ('resolved', 'closed') "
                "ORDER BY CASE priority "
                "WHEN 'urgent' THEN 0 "
                "WHEN 'high' THEN 1 "
                "WHEN 'normal' THEN 2 "
                "WHEN 'low' THEN 3 "
                "ELSE 4 END, "
                "created_at ASC, ticket_id ASC"
            ).fetchall()
        return [_ticket_from_row(row) for row in rows]
