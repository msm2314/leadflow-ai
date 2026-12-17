"""Normalization and validation helpers for contact and lead fields."""

import re
from typing import Optional


EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")


def normalize_email(email: Optional[str]) -> Optional[str]:
    """Normalize and validate an email address; return None if invalid or empty."""
    if not email:
        return None
    cleaned = email.strip().lower()
    if not EMAIL_REGEX.match(cleaned):
        return None
    return cleaned


def normalize_phone(phone: Optional[str]) -> Optional[str]:
    """Normalize a phone number to E.164-like digits; return None if invalid."""
    if not phone:
        return None
    raw = phone.strip()
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 10:
        # Default 10-digit numbers to +91 or keep 10-digit canonical if ambiguous;
        # Using +91 for 10-digit Indian mobile numbers starting 6-9, else +<digits>.
        if digits[0] in {"6", "7", "8", "9"}:
            return f"+91{digits}"
        return f"+{digits}"
    if 11 <= len(digits) <= 15:
        return f"+{digits}"
    return None


def normalize_username(username: Optional[str]) -> Optional[str]:
    """Normalize social username (lowercase, strip leading @)."""
    if not username:
        return None
    cleaned = username.strip().lstrip("@").lower()
    return cleaned or None


def normalize_currency(currency: Optional[str]) -> Optional[str]:
    """Normalize currency string to standard code."""
    if not currency:
        return None
    c = currency.strip().upper()
    mapping = {
        "RS": "INR",
        "RS.": "INR",
        "₹": "INR",
        "RUPEES": "INR",
        "INR": "INR",
        "$": "USD",
        "USD": "USD",
        "€": "EUR",
        "EUR": "EUR",
        "£": "GBP",
        "GBP": "GBP",
    }
    return mapping.get(c, c if len(c) == 3 and c.isalpha() else None)


def parse_timeline_days(timeline_text: Optional[str]) -> Optional[int]:
    """Parse a timeline string such as '7 days', '2 weeks', or '1 month' into days."""
    if timeline_text is None:
        return None
    if isinstance(timeline_text, int):
        return timeline_text if 0 < timeline_text <= 3650 else None
    text = str(timeline_text).strip().lower()
    if not text:
        return None
    match = re.search(r"(\d+)\s*(day|days|d|week|weeks|wk|wks|month|months|mo|year|years|yr)\b", text)
    if match:
        val = int(match.group(1))
        unit = match.group(2)
        if unit.startswith("d"):
            days = val
        elif unit.startswith("w"):
            days = val * 7
        elif unit.startswith("m"):
            days = val * 30
        else:
            days = val * 365
        return days if 0 < days <= 3650 else None
    if text.isdigit():
        val = int(text)
        return val if 0 < val <= 3650 else None
    return None
