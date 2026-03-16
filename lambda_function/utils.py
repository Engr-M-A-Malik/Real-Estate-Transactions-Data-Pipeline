"""
Utility helpers for the data pipeline.
- Name parsing (first / middle / last)
- Slug generation for transaction IDs
- Phone number cleaning
"""

import re
import unicodedata


# Common name suffixes to strip before parsing
_NAME_SUFFIXES = {
    "jr", "jr.", "sr", "sr.", "ii", "iii", "iv",
    "md", "phd", "dds", "esq", "mba", "cpa",
}


def parse_name(full_name: str) -> dict:
    """
    Split a full name string into first, middle, and last name components.

    Handles suffixes/credentials ("Abdul Azeez, MBA"),
    hyphenated last names ("Veronica Seva-Gonzalez"),
    apostrophes ("Liz D'Angio"), and single-word names.

    Returns dict with keys: first_name, middle_name, last_name
    """
    if not full_name or not isinstance(full_name, str):
        return {"first_name": None, "middle_name": None, "last_name": None}

    # Remove content after a comma (usually suffix/credentials like ", MBA")
    name = full_name.split(",")[0].strip()

    # Tokenize
    parts = name.split()

    # Filter out standalone suffixes that may remain
    parts = [p for p in parts if p.lower().rstrip(".") not in _NAME_SUFFIXES]

    if len(parts) == 0:
        return {"first_name": None, "middle_name": None, "last_name": None}
    elif len(parts) == 1:
        return {"first_name": parts[0], "middle_name": None, "last_name": None}
    elif len(parts) == 2:
        return {"first_name": parts[0], "middle_name": None, "last_name": parts[1]}
    else:
        # First token = first name, last token = last name, everything else = middle
        return {
            "first_name": parts[0],
            "middle_name": " ".join(parts[1:-1]),
            "last_name": parts[-1],
        }


def slugify(text: str) -> str:
    """
    Convert an arbitrary string into a URL-safe slug.
    e.g. "VAFX2254526 13724 Balmoral Greens Ave  Clifton VA 20124"
         → "vafx2254526-13724-balmoral-greens-ave-clifton-va-20124"
    """
    if not text or not isinstance(text, str):
        return ""
    # Normalize unicode → ASCII
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    text = text.lower().strip()
    # Replace any non-alphanumeric character (except hyphen) with a hyphen
    text = re.sub(r"[^a-z0-9]+", "-", text)
    # Collapse consecutive hyphens and strip leading/trailing hyphens
    text = re.sub(r"-+", "-", text).strip("-")
    return text


def clean_phone(phone) -> str:
    """
    Strip all non-digit characters and return the last 10 digits.
    Handles country-code prefix (e.g. 17039668614 → 7039668614).
    Returns None for empty / NaN values.
    """
    if phone is None or (isinstance(phone, float)):
        return None
    digits = re.sub(r"\D", "", str(phone))
    if not digits:
        return None
    # Keep last 10 digits (handles country-code prefix)
    return digits[-10:] if len(digits) >= 10 else digits
