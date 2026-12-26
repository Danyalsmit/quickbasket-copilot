"""Ticket desk storage for Feature 6 (Task 5 core).

``TicketDesk`` stores tickets in the shared SQLite database described in the
Feature 6 plan. This task implements only the storage core: creation,
validation, reading, customer-safe listing and the staff open queue. Duplicate
reuse, status changes, handover detection, triage and refund decisions are
added by later tasks.
"""

import re
import sqlite3
from datetime import datetime, timedelta
from typing import Any

from copilot.logs import log_event
from copilot.safety import mask_pii
from copilot.store import (
    _Database,
    _allocate_counter,
    _now_iso,
    normalize_order_id,
)
from copilot.triage import TicketTriage, _order_id_from_text, triage_message

REASONS = {
    "not_found": "normal",
    "asked_for_human": "normal",
    "refund_review": "high",
    "safety": "urgent",
    "legal": "high",
    "chat_flagged": "high",
    "tool_error": "normal",
}
STATUSES = {
    "open",
    "in_progress",
    "waiting_on_customer",
    "resolved",
    "closed",
}
MOVES = {
    "open": {"in_progress", "waiting_on_customer", "resolved"},
    "in_progress": {"waiting_on_customer", "resolved"},
    "waiting_on_customer": {"in_progress", "resolved"},
    "resolved": {"closed", "in_progress"},
    "closed": set(),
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
_SAFETY_WORDS = (
    "fire",
    "smoke",
    "spark",
    "sparks",
    "shock",
    "burn",
    "burnt",
    "poison",
    "poisoning",
    "vomit",
    "vomiting",
    "sick",
    "hospital",
    "aag",
    "dhuan",
    "dhuaan",
    "bimar",
    "bimaar",
    "ulti",
)
_LEGAL_WORDS = (
    "lawyer",
    "wakeel",
    "court",
    "police",
    "legal",
    "viral",
    "social media",
    "facebook",
    "tiktok",
)
_PERSON_PHRASES = (
    "human",
    "real person",
    "talk to someone",
    "talk to a person",
    "customer care",
    "manager",
    "agent se baat",
    "insaan se baat",
    "kisi se baat",
    "banday se baat",
)


def _contains_whole_phrase(text: str, phrase: str) -> bool:
    """Return True when text contains the phrase as whole words, any case."""
    words = phrase.split()
    pattern = r"(?<!\w)" + r"\s+".join(re.escape(word) for word in words)
    pattern += r"(?!\w)"
    return re.search(pattern, text, re.IGNORECASE) is not None


def detect_handover(text: str) -> str | None:
    """Detect a handover reason: safety, legal, asked_for_human or None.

    Safety words win over legal words, which win over requests for a person.
    Safety and legal words match whole words in any capitals. Person phrases
    allow any capitals and extra spaces between words.
    """
    if not isinstance(text, str) or not text.strip():
        return None
    if any(_contains_whole_phrase(text, word) for word in _SAFETY_WORDS):
        return "safety"
    if any(_contains_whole_phrase(text, word) for word in _LEGAL_WORDS):
        return "legal"
    if any(_contains_whole_phrase(text, phrase) for phrase in _PERSON_PHRASES):
        return "asked_for_human"
    return None


def _ticket_from_row(row: sqlite3.Row) -> dict[str, Any]:
    """Return one stored ticket with every documented T2 field."""
    return {field: row[field] for field in _TICKET_FIELDS}


def _later_timestamp(previous: str | None = None) -> str:
    """Return a non-empty ISO timestamp strictly later than previous."""
    now = datetime.now()
    if previous:
        try:
            previous_time = datetime.fromisoformat(previous)
        except (TypeError, ValueError):
            previous_time = None
        if previous_time is not None and now <= previous_time:
            now = previous_time + timedelta(microseconds=1)
    return now.isoformat(timespec="microseconds")


def _handover_note(
    reason: str,
    summary: str,
    chat_summary: str,
) -> str:
    """Build one staff-only note describing a matching handover."""
    note = f"Second handover ({reason}): {summary}"
    if chat_summary:
        note = f"{note} | Chat: {chat_summary}"
    return mask_pii(note)


def _append_note(existing: str | None, note: str) -> str:
    """Append one note to the current internal note text."""
    if existing:
        return f"{existing}\n{note}"
    return note


def _highest_priority(*priorities: str | None) -> str:
    """Return the highest valid priority among the supplied values."""
    best = "low"
    for priority in priorities:
        if priority in _PRIORITY_RANK and (
            _PRIORITY_RANK[priority] > _PRIORITY_RANK[best]
        ):
            best = priority
    return best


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
            columns = ", ".join(_TICKET_FIELDS)
            if normalized_order_id is not None:
                duplicate = connection.execute(
                    f"SELECT {columns} FROM tickets "
                    "WHERE customer_id = ? AND order_id = ? "
                    "AND status NOT IN ('resolved', 'closed') "
                    "ORDER BY rowid LIMIT 1",
                    (customer_id, normalized_order_id),
                ).fetchone()
            else:
                duplicate = connection.execute(
                    f"SELECT {columns} FROM tickets "
                    "WHERE customer_id = ? AND order_id IS NULL "
                    "AND reason = ? "
                    "AND status NOT IN ('resolved', 'closed') "
                    "ORDER BY rowid LIMIT 1",
                    (customer_id, reason),
                ).fetchone()
            if duplicate is not None:
                existing = _ticket_from_row(duplicate)
                note = _handover_note(
                    reason,
                    summary,
                    stored_chat_summary,
                )
                combined_note = _append_note(
                    existing["internal_note"],
                    note,
                )
                existing_priority = existing["priority"]
                if reason == "safety":
                    existing_priority = "urgent"
                now = _later_timestamp(existing["updated_at"])
                connection.execute(
                    "UPDATE tickets SET internal_note = ?, priority = ?, "
                    "updated_at = ? WHERE ticket_id = ?",
                    (
                        combined_note,
                        existing_priority,
                        now,
                        existing["ticket_id"],
                    ),
                )
                return {
                    "ok": True,
                    "ticket_id": existing["ticket_id"],
                    "status": existing["status"],
                    "existing": True,
                }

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
        self._log_event(
            "ticket_created",
            ticket_id=ticket_id,
            reason=reason,
            priority=stored_priority,
            customer_id=customer_id,
        )
        if reason == "refund_review" and refund_amount is not None:
            self._log_event(
                "refund_ticket",
                ticket_id=ticket_id,
                amount=refund_amount,
                customer_id=customer_id,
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

    def add_note(self, ticket_id: str, text: str) -> dict[str, Any]:
        """Append a staff-only note and advance the ticket's updated time.

        Returns {'ok': True} on success or {'ok': False, 'error': str} when
        the ticket is missing or the note text is empty.
        """
        if not isinstance(text, str) or not text.strip():
            return {"ok": False, "error": "Note text cannot be empty."}
        with self._db.write_transaction() as connection:
            row = connection.execute(
                "SELECT internal_note, updated_at FROM tickets "
                "WHERE ticket_id = ?",
                (ticket_id,),
            ).fetchone()
            if row is None:
                return {"ok": False, "error": "Ticket not found."}
            combined_note = _append_note(row["internal_note"], text)
            now = _later_timestamp(row["updated_at"])
            connection.execute(
                "UPDATE tickets SET internal_note = ?, updated_at = ? "
                "WHERE ticket_id = ?",
                (combined_note, now, ticket_id),
            )
        return {"ok": True}

    def _log_event(self, event: str, **fields: Any) -> None:
        """Write one INFO log line only when this desk has a log path."""
        if self.log_path is None:
            return
        log_event(self.log_path, event, level="INFO", **fields)

    def _log_ticket_updated(
        self,
        ticket_id: str,
        status: str,
        customer_id: str | None = None,
    ) -> None:
        """Write one INFO ticket_updated line only when a log path is set."""
        fields: dict[str, Any] = {
            "ticket_id": ticket_id,
            "status": status,
        }
        if customer_id is not None:
            fields["customer_id"] = customer_id
        self._log_event("ticket_updated", **fields)

    def log_refund_paid(
        self,
        refund_id: str,
        amount: int,
        customer_id: str | None = None,
    ) -> None:
        """Log one successful automatic or staff-approved refund payment."""
        fields: dict[str, Any] = {
            "refund_id": refund_id,
            "amount": amount,
        }
        if customer_id is not None:
            fields["customer_id"] = customer_id
        self._log_event("refund_paid", **fields)

    def open_ticket_for_order(
        self,
        customer_id: str,
        order_id: str | None,
    ) -> dict[str, Any] | None:
        """Return the oldest open ticket for this customer and order."""
        columns = ", ".join(_TICKET_FIELDS)
        if order_id is None:
            return None
        normalized = normalize_order_id(order_id)
        if normalized is None:
            return None
        with self._db.connection() as connection:
            row = connection.execute(
                f"SELECT {columns} FROM tickets "
                "WHERE customer_id = ? AND order_id = ? "
                "AND status NOT IN ('resolved', 'closed') "
                "ORDER BY rowid LIMIT 1",
                (customer_id, normalized),
            ).fetchone()
        if row is None:
            return None
        return _ticket_from_row(row)

    def attach_refund_details(
        self,
        ticket_id: str,
        sku: str,
        amount: int,
        refund_reason: str,
    ) -> dict[str, Any]:
        """Attach refund details to an open ticket that has none.

        Keeps the ticket number, original reason and current status, raises its
        priority to the higher of its current priority and high, advances the
        updated time, and logs ticket_updated and refund_ticket.
        """
        if not isinstance(sku, str) or not sku.strip():
            return {"ok": False, "error": "Refund SKU is required."}
        if (
            not isinstance(amount, int)
            or isinstance(amount, bool)
            or amount <= 0
        ):
            return {"ok": False, "error": "Refund amount is invalid."}
        if not isinstance(refund_reason, str) or not refund_reason.strip():
            return {"ok": False, "error": "Refund reason is required."}
        clean_sku = sku.strip()
        clean_reason = refund_reason.strip()
        with self._db.write_transaction() as connection:
            row = connection.execute(
                "SELECT status, priority, updated_at, customer_id, "
                "refund_sku, refund_amount, refund_reason "
                "FROM tickets WHERE ticket_id = ?",
                (ticket_id,),
            ).fetchone()
            if row is None:
                return {"ok": False, "error": "Ticket not found."}
            current_status = row["status"]
            if current_status in ("resolved", "closed"):
                return {
                    "ok": False,
                    "error": "Resolved or closed tickets cannot be updated.",
                }
            has_refund_details = (
                row["refund_sku"] not in (None, "")
                or row["refund_amount"] is not None
                or row["refund_reason"] not in (None, "")
            )
            if has_refund_details:
                return {
                    "ok": False,
                    "error": "Ticket already has refund details.",
                }
            priority = _highest_priority(row["priority"], "high")
            now = _later_timestamp(row["updated_at"])
            connection.execute(
                "UPDATE tickets SET refund_sku = ?, refund_amount = ?, "
                "refund_reason = ?, priority = ?, updated_at = ? "
                "WHERE ticket_id = ?",
                (
                    clean_sku,
                    amount,
                    clean_reason,
                    priority,
                    now,
                    ticket_id,
                ),
            )
            customer_id = row["customer_id"]
        self._log_ticket_updated(ticket_id, current_status, customer_id)
        self._log_event(
            "refund_ticket",
            ticket_id=ticket_id,
            amount=amount,
            customer_id=customer_id,
        )
        return {
            "ok": True,
            "ticket_id": ticket_id,
            "status": current_status,
            "existing": True,
            "amount": amount,
        }

    def set_status(self, ticket_id: str, status: str) -> dict[str, Any]:
        """Change a ticket status only when the T3 move table allows it.

        A refused change leaves the ticket and its updated time unchanged and
        writes no log. A successful change advances updated_at and logs one
        INFO `ticket_updated` line when this desk has a log path.
        """
        if status not in STATUSES:
            return {"ok": False, "error": "Unknown ticket status."}
        with self._db.write_transaction() as connection:
            row = connection.execute(
                "SELECT status, updated_at, customer_id FROM tickets "
                "WHERE ticket_id = ?",
                (ticket_id,),
            ).fetchone()
            if row is None:
                return {"ok": False, "error": "Ticket not found."}
            current = row["status"]
            if status not in MOVES.get(current, set()):
                return {
                    "ok": False,
                    "error": f"Cannot change ticket from {current} to {status}.",
                }
            now = _later_timestamp(row["updated_at"])
            connection.execute(
                "UPDATE tickets SET status = ?, updated_at = ? "
                "WHERE ticket_id = ?",
                (status, now, ticket_id),
            )
            customer_id = row["customer_id"]
        self._log_ticket_updated(ticket_id, status, customer_id)
        return {"ok": True}

    def reply(self, ticket_id: str, text: str) -> dict[str, Any]:
        """Save a staff reply and move the ticket to waiting_on_customer.

        Resolved and closed tickets, missing tickets and empty reply text are
        refused with a clear error, changing nothing and logging nothing.
        """
        if not isinstance(text, str) or not text.strip():
            return {"ok": False, "error": "Reply text cannot be empty."}
        with self._db.write_transaction() as connection:
            row = connection.execute(
                "SELECT status, updated_at, customer_id FROM tickets "
                "WHERE ticket_id = ?",
                (ticket_id,),
            ).fetchone()
            if row is None:
                return {"ok": False, "error": "Ticket not found."}
            current = row["status"]
            if current in ("resolved", "closed"):
                return {
                    "ok": False,
                    "error": "Resolved or closed tickets cannot be replied to.",
                }
            now = _later_timestamp(row["updated_at"])
            connection.execute(
                "UPDATE tickets SET staff_reply = ?, status = ?, "
                "updated_at = ? WHERE ticket_id = ?",
                (text, "waiting_on_customer", now, ticket_id),
            )
            customer_id = row["customer_id"]
        self._log_ticket_updated(ticket_id, "waiting_on_customer", customer_id)
        return {"ok": True}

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


def attach_refund_note(
    desk: TicketDesk,
    ticket_id: str,
    sku: str,
    amount: int,
    refund_reason: str,
) -> dict[str, Any]:
    """Add one masked note describing a new refund request on a ticket."""
    note = mask_pii(
        f"New refund request: {sku}, amount {amount}, "
        f"refund reason {refund_reason}."
    )
    return desk.add_note(ticket_id, note)


def _is_refund_ticket(ticket: dict[str, Any]) -> bool:
    """Return True only when a ticket has all three refund details."""
    return (
        ticket.get("refund_sku") not in (None, "")
        and ticket.get("refund_amount") is not None
        and ticket.get("refund_reason") not in (None, "")
    )


def _resolve_ticket(
    desk: TicketDesk,
    ticket_id: str,
    staff_reply: str | None = None,
) -> dict[str, Any]:
    """Mark an open ticket resolved, optionally saving a staff reply."""
    with desk._db.write_transaction() as connection:
        row = connection.execute(
            "SELECT status, updated_at, customer_id FROM tickets "
            "WHERE ticket_id = ?",
            (ticket_id,),
        ).fetchone()
        if row is None:
            return {"ok": False, "error": "Ticket not found."}
        current = row["status"]
        if current in ("resolved", "closed"):
            return {
                "ok": False,
                "error": "Resolved or closed tickets cannot be updated.",
            }
        now = _later_timestamp(row["updated_at"])
        if staff_reply is None:
            connection.execute(
                "UPDATE tickets SET status = 'resolved', updated_at = ? "
                "WHERE ticket_id = ?",
                (now, ticket_id),
            )
        else:
            connection.execute(
                "UPDATE tickets SET status = 'resolved', staff_reply = ?, "
                "updated_at = ? WHERE ticket_id = ?",
                (staff_reply, now, ticket_id),
            )
        customer_id = row["customer_id"]
    desk._log_ticket_updated(ticket_id, "resolved", customer_id)
    return {"ok": True, "customer_id": customer_id}


def approve_refund_ticket(
    desk: TicketDesk,
    store: Any,
    ticket_id: str,
) -> dict[str, Any]:
    """Recheck every refund rule, pay once and resolve the refund ticket."""
    ticket = desk.get(ticket_id)
    if ticket is None:
        return {"ok": False, "error": "Ticket not found."}
    if ticket["status"] in ("resolved", "closed"):
        return {
            "ok": False,
            "error": "Resolved or closed tickets cannot be approved.",
        }
    if not _is_refund_ticket(ticket):
        return {"ok": False, "error": "Ticket has no refund details."}
    order_id = ticket.get("order_id")
    if not isinstance(order_id, str) or not order_id:
        return {"ok": False, "error": "Refund ticket has no order."}
    issued = store.issue_refund(
        order_id,
        ticket["refund_sku"],
        ticket["refund_reason"],
    )
    if issued.get("ok") is not True:
        return {
            "ok": False,
            "error": str(issued.get("error", "Refund was refused.")),
        }
    resolved = _resolve_ticket(desk, ticket_id)
    if resolved.get("ok") is not True:
        return {
            "ok": False,
            "error": str(
                resolved.get("error", "Could not resolve the ticket.")
            ),
        }
    refund_id = issued["refund_id"]
    amount = issued["amount"]
    desk.log_refund_paid(refund_id, amount, ticket["customer_id"])
    return {"ok": True, "refund_id": refund_id, "amount": amount}


def reject_refund_ticket(
    desk: TicketDesk,
    ticket_id: str,
    reason: str,
) -> dict[str, Any]:
    """Save a non-empty rejection reason as the reply and resolve the ticket."""
    if not isinstance(reason, str) or not reason.strip():
        return {"ok": False, "error": "Rejection reason cannot be empty."}
    ticket = desk.get(ticket_id)
    if ticket is None:
        return {"ok": False, "error": "Ticket not found."}
    if ticket["status"] in ("resolved", "closed"):
        return {
            "ok": False,
            "error": "Resolved or closed tickets cannot be rejected.",
        }
    if not _is_refund_ticket(ticket):
        return {"ok": False, "error": "Ticket has no refund details."}
    resolved = _resolve_ticket(desk, ticket_id, staff_reply=reason)
    if resolved.get("ok") is not True:
        return {
            "ok": False,
            "error": str(resolved.get("error", "Could not reject the ticket.")),
        }
    return {"ok": True}


def create_triaged_ticket(
    desk: TicketDesk,
    model: Any,
    customer_id: str,
    reason: str,
    summary: str,
    category: str = "other",
    priority: str | None = None,
    order_id: str | None = None,
    chat_summary: str = "",
    refund: dict[str, Any] | None = None,
    message: str = "",
) -> dict[str, Any]:
    """Triage once, then safely create a ticket with usable triage details.

    T6/R19-R23: normal tickets use the triage category, priority at least the
    higher of the reason and triage priorities, canonical order ID, and the
    summary capped at 120 characters. chat_flagged tickets still run triage
    but keep category 'other' and summary 'Chat blocked 3 times', allowing
    only a higher priority or an order ID. Any triage error or unusable answer
    falls back to the supplied values and still saves the ticket. Uses only
    the supplied model and never creates one.
    """
    triage_text = (
        message if isinstance(message, str) and message.strip() else summary
    )
    fallback_category = "other" if reason == "chat_flagged" else category
    fallback_summary = (
        "Chat blocked 3 times" if reason == "chat_flagged" else summary
    )
    try:
        structured_replies = getattr(model, "structured_replies", None)
        if isinstance(structured_replies, list) and not structured_replies:
            raise ValueError("No scripted triage reply.")
        triage = triage_message(triage_text, model)
        if not isinstance(triage, TicketTriage) or not triage.summary.strip():
            raise ValueError("Unusable triage summary.")
    except Exception:
        fallback_order_id = order_id
        if fallback_order_id is None and isinstance(triage_text, str):
            fallback_order_id = _order_id_from_text(triage_text)
        return desk.create(
            customer_id,
            reason,
            fallback_summary,
            category=fallback_category,
            priority=priority,
            order_id=fallback_order_id,
            chat_summary=chat_summary,
            refund=refund,
        )

    merged_priority = _highest_priority(
        REASONS.get(reason, "normal"),
        priority,
        triage.priority,
    )
    final_order_id = triage.order_id or order_id
    if reason == "chat_flagged":
        final_category = "other"
        final_summary = "Chat blocked 3 times"
    else:
        final_category = triage.category
        final_summary = triage.summary[:120]
    return desk.create(
        customer_id,
        reason,
        final_summary,
        category=final_category,
        priority=merged_priority,
        order_id=final_order_id,
        chat_summary=chat_summary,
        refund=refund,
    )
