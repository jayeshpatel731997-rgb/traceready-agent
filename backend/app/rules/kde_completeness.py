"""Pure, deterministic KDE-per-CTE validation."""

import re
from datetime import date, datetime
from typing import Any, Mapping

from dateutil.parser import isoparse

from ..config import KDE_PROFILES, TLC_FORMAT_PATTERN
from ..schemas import CTERecord, KDEValidationResult

TLC_FIELDS = {"tlc", "output_tlc"}
TEXT_FIELDS = {
    "tlc_source", "tlc_source_location", "product_description", "unit_of_measure",
    "location", "ship_from", "ship_to", "reference_doc_type", "reference_doc_number",
}


def _payload(cte: CTERecord) -> dict[str, Any]:
    values = dict(cte.kde_payload)
    for name in ("event_date", "ship_from", "ship_to", "reference_doc_type", "reference_doc_number"):
        value = getattr(cte, name)
        if value is not None:
            values.setdefault(name, value)
    return values


def _present(value: Any) -> bool:
    return value is not None and value != "" and value != []


def _valid(field: str, value: Any) -> bool:
    if field in TLC_FIELDS:
        return isinstance(value, str) and re.fullmatch(TLC_FORMAT_PATTERN, value) is not None
    if field == "input_tlcs":
        return isinstance(value, list) and bool(value) and all(
            isinstance(item, str) and re.fullmatch(TLC_FORMAT_PATTERN, item) for item in value
        )
    if field == "event_date":
        if isinstance(value, (date, datetime)):
            return True
        if isinstance(value, str):
            try:
                isoparse(value)
                return True
            except (TypeError, ValueError, OverflowError):
                return False
        return False
    if field == "quantity":
        return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0
    if field in TEXT_FIELDS:
        return isinstance(value, str) and bool(value.strip())
    return _present(value)


def validate_kdes(
    cte: CTERecord,
    profile: str | Mapping[str, tuple[str, ...]] = "baseline",
) -> KDEValidationResult:
    requirements = KDE_PROFILES[profile] if isinstance(profile, str) else profile
    if cte.type not in requirements:
        return KDEValidationResult(complete=False, missing=[], invalid=["cte_type"])
    values = _payload(cte)
    missing = sorted(field for field in requirements[cte.type] if not _present(values.get(field)))
    invalid = sorted(
        field for field in requirements[cte.type]
        if field not in missing and not _valid(field, values[field])
    )
    return KDEValidationResult(complete=not missing and not invalid, missing=missing, invalid=invalid)
