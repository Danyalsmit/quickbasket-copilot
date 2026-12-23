"""TEMPORARY Feature 5 ticket stub, to be completed in Feature 6.

This module currently provides only an in-memory ``TicketDesk`` stand-in with
the documented ``create`` and ``for_customer`` calls from
``TECH-REQUIREMENTS-PHASE-2.md`` section 4.

Feature 6 will replace this stub with the real SQLite ticket desk, ticket
records, duplicate-ticket rule, status changes, triage and refund tickets.
Until then, nothing is stored on disk and no Feature 6 rules are implemented.
"""

from typing import Any


class TicketDesk:
    """TEMPORARY in-memory ticket desk stub for Feature 5.

    Only the documented ``create`` and ``for_customer`` methods are provided.
    Feature 6 must replace this class with the full ticket desk.
    """

    def __init__(self, db_path: str = ":memory:") -> None:
        """Create an empty in-memory ticket list.

        ``db_path`` matches the Feature 6 constructor signature only. This
        temporary stub never creates or opens a database file.
        """
        self.db_path = db_path
        self._tickets: list[dict[str, Any]] = []
        self._next_number = 1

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
        """Create one temporary in-memory ticket and return its public result.

        This stub accepts the documented Feature 6 inputs but implements no
        validation, triage, duplicate check, status rules or refund tickets.
        It always reports ``existing: False`` and status ``open``.
        """
        ticket_id = f"T-{self._next_number:04d}"
        self._next_number += 1
        self._tickets.append(
            {
                "ticket_id": ticket_id,
                "customer_id": customer_id,
                "reason": reason,
                "summary": summary,
                "order_id": order_id,
                "status": "open",
                "staff_reply": None,
            }
        )
        return {
            "ok": True,
            "ticket_id": ticket_id,
            "status": "open",
            "existing": False,
        }

    def for_customer(self, customer_id: str) -> list[dict[str, Any]]:
        """Return only this customer's documented ticket fields.

        TEMPORARY Feature 5 stub: the full Feature 6 ticket desk replaces this.
        """
        fields = ("ticket_id", "status", "summary", "order_id", "staff_reply")
        return [
            {field: ticket[field] for field in fields}
            for ticket in self._tickets
            if ticket["customer_id"] == customer_id
        ]
