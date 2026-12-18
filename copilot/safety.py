"""Privacy helpers for QuickBasket: hide personal data before it is shown."""

import re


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
