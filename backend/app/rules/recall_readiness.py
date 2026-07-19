"""Pure deterministic recall-readiness and sortable extract assembly."""

from collections import Counter
from typing import Iterable, Mapping, Sequence

from ..schemas import CTERecord, RecallReadinessResult, TraceabilityGap, TransformationLinkRecord
from .kde_completeness import validate_kdes
from .traceability_graph import verify_traceability_chain


def assess_recall_readiness(
    target_lot_id: str,
    ctes: Iterable[CTERecord],
    transformation_links: Iterable[TransformationLinkRecord] = (),
    expected_route: Sequence[str] = (),
    profile: str = "romaine_demo",
) -> RecallReadinessResult:
    chain = verify_traceability_chain(target_lot_id, ctes, transformation_links)
    gaps = list(chain.gaps)

    for cte in chain.ctes:
        result = validate_kdes(cte, profile)
        if not result.complete:
            parts = []
            if result.missing:
                parts.append(f"missing: {', '.join(result.missing)}")
            if result.invalid:
                parts.append(f"invalid: {', '.join(result.invalid)}")
            gaps.append(TraceabilityGap(
                gap_type="missing_kde", lot_id=cte.lot_id, cte_id=cte.id,
                detail="; ".join(parts),
            ))

    actual = Counter(item.type for item in chain.ctes)
    required = Counter(expected_route)
    for cte_type in sorted(required):
        if actual[cte_type] < required[cte_type]:
            gaps.append(TraceabilityGap(
                gap_type="broken_traceback", lot_id=target_lot_id,
                detail=f"Expected route requires {required[cte_type]} {cte_type} CTE(s); found {actual[cte_type]}.",
            ))

    gaps.sort(key=lambda gap: (gap.gap_type, gap.lot_id, gap.cte_id or "", gap.detail))
    rows = []
    for cte in chain.ctes:
        row = {
            "event_date": cte.event_date.isoformat() if cte.event_date else "",
            "cte_type": cte.type,
            "cte_id": cte.id,
            "lot_id": cte.lot_id,
            "party_id": cte.party_id,
            "shipment_link_id": cte.shipment_link_id or "",
            "ship_from": cte.ship_from or "",
            "ship_to": cte.ship_to or "",
            "reference_doc_type": cte.reference_doc_type or "",
            "reference_doc_number": cte.reference_doc_number or "",
        }
        for key in sorted(cte.kde_payload):
            value = cte.kde_payload[key]
            row[key] = "|".join(value) if isinstance(value, list) else value
        rows.append(row)
    rows.sort(key=lambda row: (row["event_date"], row["cte_type"], row["cte_id"]))
    return RecallReadinessResult(ready=not gaps, blocking_gaps=gaps, extract_rows=rows)
