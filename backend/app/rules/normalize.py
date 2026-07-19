"""Pure canonicalization used before any deterministic linkage comparison.

The rules intentionally do not use semantic or fuzzy matching. Equal canonical
values are evidence only that explicit character-level rules produced equality.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime
from typing import Literal

from ..config import DATE_INPUT_FORMATS, IDENTIFIER_CANONICAL_SEPARATOR, IDENTIFIER_SEPARATOR_PATTERN

IdentifierKind = Literal["lot", "tlc", "location", "shipment_ref"]


def normalize_identifier(value: str | None, kind: IdentifierKind) -> str | None:
    """Return a conservative canonical identifier, or ``None`` when blank.

    ``kind`` is explicit for auditability and prevents callers from silently
    applying this rule to free-form descriptions or party names. The current
    character rules are shared by all supported identifier kinds.
    """
    if kind not in {"lot", "tlc", "location", "shipment_ref"}:
        raise ValueError(f"Unsupported identifier kind: {kind}")
    if value is None:
        return None
    normalized = unicodedata.normalize("NFKC", str(value)).strip().upper()
    normalized = re.sub(IDENTIFIER_SEPARATOR_PATTERN, IDENTIFIER_CANONICAL_SEPARATOR, normalized)
    normalized = re.sub(
        rf"{re.escape(IDENTIFIER_CANONICAL_SEPARATOR)}+",
        IDENTIFIER_CANONICAL_SEPARATOR,
        normalized,
    ).strip(IDENTIFIER_CANONICAL_SEPARATOR)
    return normalized or None


def normalize_date(value: str | date | datetime | None) -> date | None:
    """Parse only configured formats; never guess an unknown/ambiguous format."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = unicodedata.normalize("NFKC", str(value)).strip()
    for date_format in DATE_INPUT_FORMATS:
        try:
            return datetime.strptime(text, date_format).date()
        except ValueError:
            continue
    return None
