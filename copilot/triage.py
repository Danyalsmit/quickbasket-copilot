"""Mandatory ticket triage for Feature 6 (R19 to R23).

``triage_message`` asks the supplied chat model for one structured
``TicketTriage`` result and then applies the plain-Python priority, order ID
and summary rules. This module never creates a model.
"""

import re
from typing import Any, Literal

from pydantic import BaseModel

from copilot.store import normalize_order_id

_CATEGORIES = (
    "order_status",
    "refund",
    "delivery_problem",
    "product_question",
    "complaint",
    "other",
)
_PRIORITIES = ("low", "normal", "high", "urgent")
_LANGUAGES = ("english", "urdu", "roman_urdu", "mixed")
_PRIORITY_RANK = {
    "low": 0,
    "normal": 1,
    "high": 2,
    "urgent": 3,
}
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


class TicketTriage(BaseModel):
    """The fixed structured triage answer required by R19."""

    category: Literal[
        "order_status",
        "refund",
        "delivery_problem",
        "product_question",
        "complaint",
        "other",
    ]
    priority: Literal["low", "normal", "high", "urgent"]
    language: Literal["english", "urdu", "roman_urdu", "mixed"]
    order_id: str | None = None
    summary: str
    needs_human: bool


def _contains_whole_phrase(text: str, phrase: str) -> bool:
    """Return True when text contains the phrase as whole words, any case."""
    words = phrase.split()
    pattern = r"(?<!\w)" + r"\s+".join(re.escape(word) for word in words)
    pattern += r"(?!\w)"
    return re.search(pattern, text, re.IGNORECASE) is not None


def _order_id_from_text(text: str) -> str | None:
    """Find the first order ID in an accepted message form, canonicalised."""
    if not isinstance(text, str):
        return None
    match = re.search(
        r"(?<![A-Za-z0-9])#?qb[ -]?(\d{4})(?!\d)",
        text,
        re.IGNORECASE,
    )
    if match is None:
        return None
    return f"QB-{match.group(1)}"


def apply_priority_rules(triage: TicketTriage, text: str) -> TicketTriage:
    """Apply R20 to R23 to a triage result and return a new TicketTriage.

    Safety words force urgent priority and a human; legal words raise the
    priority to at least high and need a human. The order ID is canonical
    ``QB-####`` or None, using the message when triage missed it. The summary
    is one line and at most 120 characters. The input object is not changed.
    """
    order_id = None
    if isinstance(triage.order_id, str):
        order_id = normalize_order_id(triage.order_id)
    if order_id is None and isinstance(text, str):
        order_id = _order_id_from_text(text)

    priority = triage.priority
    needs_human = triage.needs_human
    if isinstance(text, str) and any(
        _contains_whole_phrase(text, word) for word in _SAFETY_WORDS
    ):
        priority = "urgent"
        needs_human = True
    elif isinstance(text, str) and any(
        _contains_whole_phrase(text, word) for word in _LEGAL_WORDS
    ):
        if _PRIORITY_RANK[priority] < _PRIORITY_RANK["high"]:
            priority = "high"
        needs_human = True

    summary = triage.summary
    if isinstance(summary, str):
        summary = summary.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
        summary = summary[:120]
    else:
        summary = ""

    return triage.model_copy(
        update={
            "priority": priority,
            "order_id": order_id,
            "summary": summary,
            "needs_human": needs_human,
        }
    )


def triage_message(text: str, model: Any) -> TicketTriage:
    """Triage one customer message using the supplied chat model.

    Calls ``model.with_structured_output(TicketTriage)`` once, validates the
    result as a ``TicketTriage`` and returns a new result after applying
    R20 to R23. Errors from the model are left to the caller's safe fallback.
    """
    structured = model.with_structured_output(TicketTriage)
    result = structured.invoke(text)
    if isinstance(result, TicketTriage):
        triage = result
    else:
        triage = TicketTriage.model_validate(result)
    return apply_priority_rules(triage, text)
