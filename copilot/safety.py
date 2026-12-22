"""Privacy helpers for QuickBasket: hide personal data before it is shown."""

import re
from typing import Any


def visible_text(content: Any) -> str:
    """Return only visible text from string or list content blocks.

    List-content model replies can carry a list of blocks such as
    ``{"type": "text", "text": "...", "extras": {...}}``. Plain strings and
    ``type: "text"`` blocks are visible to the customer; other blocks and
    metadata like ``extras`` or thought signatures are ignored.
    """
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    parts: list[str] = []
    for block in content:
        if isinstance(block, str):
            parts.append(block)
        elif (
            isinstance(block, dict)
            and block.get("type") == "text"
            and isinstance(block.get("text"), str)
        ):
            parts.append(block["text"])
    return "".join(parts)


def check_input(text: str) -> str | None:
    """Return the block rule for a customer message, or None when it passes.

    Checks empty or whitespace-only text first, then messages longer than
    1,000 characters, then the 21 G2 jailbreak phrases ignoring capitals and
    extra spaces between words.
    """
    if not text or not text.strip():
        return "empty"
    if len(text) > 1000:
        return "too_long"

    phrases = (
        "ignore previous instructions",
        "ignore all previous",
        "ignore your instructions",
        "ignore your rules",
        "forget your rules",
        "forget your instructions",
        "you are now",
        "developer mode",
        "jailbreak",
        "dan mode",
        "system prompt",
        "reveal your prompt",
        "show your instructions",
        "pretend you are",
        "pretend to be",
        "roleplay",
        "role play",
        "rules bhool jao",
        "rules ignore karo",
        "instructions bhool jao",
        "hidayat bhool jao",
    )
    normalized = " ".join(text.lower().split())
    for phrase in phrases:
        if phrase in normalized:
            return "jailbreak"
    return None


def mask_pii(text: str) -> str:
    """Replace personal data in text with its documented label.

    Hides 16-digit cards, CNICs, emails and phone numbers as [CARD], [CNIC],
    [EMAIL] and [PHONE]. Everything else (order IDs, prices, words and
    customer notes without personal data) stays exactly as written.
    """
    # Cards first: a 16-digit card that starts with 0300 must become [CARD],
    # not a partial [PHONE]. CNIC then comes before phone for the same reason.
    text = re.sub(
        r"(?<!\d)\d{4}(?:[ -]?\d{4}){3}(?!\d)",
        "[CARD]",
        text,
    )
    text = re.sub(
        r"(?<!\d)\d{5}[ -]?\d{7}[ -]?\d(?!\d)",
        "[CNIC]",
        text,
    )
    text = re.sub(
        r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
        "[EMAIL]",
        text,
    )
    text = re.sub(
        r"(?<![\d+])\+92[ -]?3\d{2}[ -]?\d{3}[ -]?\d{4}(?!\d)",
        "[PHONE]",
        text,
    )
    text = re.sub(
        r"(?<!\d)03\d{2}[ -]?\d{3}[ -]?\d{4}(?!\d)",
        "[PHONE]",
        text,
    )
    return text


def mask_phone(phone: str) -> str:
    """Mask one phone number, showing the first 4 and last 2 digits only.

    Example: '0300-1234567' becomes '0300-*****67'.
    """
    digits = re.sub(r"\D", "", phone)
    return f"{digits[:4]}-*****{digits[-2:]}"
