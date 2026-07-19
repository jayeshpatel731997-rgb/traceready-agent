"""Draft-only artifacts whose facts come exclusively from deterministic results."""

from __future__ import annotations

import re

from ..schemas import CTERecord, FDASummary, KDERequest, KDEValidationResult, RecallReadinessResult
from .ai_client import AIClient, get_ai_client


def _require_exactly_once(narrative: str, values: list[str], label: str) -> None:
    for value in values:
        pattern = rf"(?<![A-Za-z0-9_]){re.escape(value)}(?![A-Za-z0-9_])"
        count = len(re.findall(pattern, narrative))
        if count != 1:
            raise ValueError(f"Narrative must contain {label} {value!r} exactly once; found {count}")


def draft_kde_request(
    partner: str,
    cte: CTERecord,
    validation_result: KDEValidationResult,
    client: AIClient | None = None,
) -> KDERequest:
    if validation_result.complete:
        raise ValueError("A KDE request requires a deterministic validation gap")
    facts = {
        "partner": partner,
        "cte_id": cte.id,
        "lot_id": cte.lot_id,
        "missing_kdes": list(validation_result.missing),
        "invalid_kdes": list(validation_result.invalid),
    }
    narrative = (client or get_ai_client()).narrative("kde_request", facts).strip()
    if not narrative:
        raise ValueError("Narrative body cannot be empty")
    _require_exactly_once(narrative, facts["missing_kdes"], "missing KDE")
    _require_exactly_once(narrative, facts["invalid_kdes"], "invalid KDE")
    return KDERequest(**facts, narrative_body=narrative)


def draft_fda_summary(
    target_lot: str,
    recall_readiness_result: RecallReadinessResult,
    client: AIClient | None = None,
) -> FDASummary:
    gaps = [gap.detail for gap in recall_readiness_result.blocking_gaps]
    facts = {
        "target_lot": target_lot,
        "ready": recall_readiness_result.ready,
        "extract_row_count": len(recall_readiness_result.extract_rows),
        "blocking_gaps": gaps,
    }
    narrative = (client or get_ai_client()).narrative("fda_summary", facts).strip()
    if not narrative:
        raise ValueError("Narrative body cannot be empty")
    if narrative.count(target_lot) != 1:
        raise ValueError("Narrative must contain the target lot exactly once")
    if narrative.count(str(facts["extract_row_count"])) != 1:
        raise ValueError("Narrative must contain the extract row count exactly once")
    if facts["ready"]:
        if len(re.findall(r"(?<!not )\bready\b", narrative, flags=re.IGNORECASE)) != 1 or re.search(r"\bnot ready\b", narrative, flags=re.IGNORECASE):
            raise ValueError("Narrative must preserve the ready decision exactly")
    elif len(re.findall(r"\bnot ready\b", narrative, flags=re.IGNORECASE)) != 1:
        raise ValueError("Narrative must preserve the not-ready decision exactly")
    _require_exactly_once(narrative, gaps, "blocking gap")
    return FDASummary(**facts, narrative_body=narrative)
