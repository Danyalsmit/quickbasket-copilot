"""Store tools for QuickBasket: order lookup, search, refunds and tickets."""

import re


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
