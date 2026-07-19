"""Pure deterministic lot-chain traversal using explicit edges."""

from collections import defaultdict, deque
from datetime import date
from typing import Iterable

from ..schemas import CTERecord, ChainResult, TraceabilityGap, TransformationLinkRecord

ORIGIN_TYPES = {"harvesting", "initial_packing", "first_receiving"}


def _shipment_matches(shipping: CTERecord, receiving: CTERecord) -> bool:
    return bool(
        shipping.shipment_link_id
        and shipping.shipment_link_id == receiving.shipment_link_id
        and shipping.lot_id == receiving.lot_id
        and shipping.ship_from == receiving.ship_from
        and shipping.ship_to == receiving.ship_to
        and shipping.event_date is not None
        and receiving.event_date is not None
        and shipping.event_date <= receiving.event_date
    )


def verify_traceability_chain(
    target_lot_id: str,
    ctes: Iterable[CTERecord],
    transformation_links: Iterable[TransformationLinkRecord] = (),
) -> ChainResult:
    records = sorted(list(ctes), key=lambda item: (item.event_date or date.min, item.id))
    links = sorted(
        list(transformation_links), key=lambda item: (item.output_lot_id, item.input_lot_id)
    )
    by_lot: dict[str, list[CTERecord]] = defaultdict(list)
    for record in records:
        by_lot[record.lot_id].append(record)

    inputs_by_output: dict[str, set[str]] = defaultdict(set)
    outputs_by_input: dict[str, set[str]] = defaultdict(set)
    for link in links:
        inputs_by_output[link.output_lot_id].add(link.input_lot_id)
        outputs_by_input[link.input_lot_id].add(link.output_lot_id)

    # Follow transformations in both directions; a visited set makes cycles safe.
    reachable: set[str] = set()
    queue = deque([target_lot_id])
    while queue:
        lot_id = queue.popleft()
        if lot_id in reachable:
            continue
        reachable.add(lot_id)
        queue.extend(sorted(inputs_by_output.get(lot_id, set()) | outputs_by_input.get(lot_id, set())))

    chain_ctes = [record for record in records if record.lot_id in reachable]
    gaps: list[TraceabilityGap] = []

    for record in chain_ctes:
        if record.type == "receiving":
            candidates = [item for item in by_lot[record.lot_id] if item.type == "shipping"]
            if not any(_shipment_matches(item, record) for item in candidates):
                gaps.append(TraceabilityGap(
                    gap_type="orphan_receiving", lot_id=record.lot_id, cte_id=record.id,
                    detail="No prior shipping CTE matches shipment key, TLC lot, endpoints, and chronology.",
                ))
        elif record.type == "shipping":
            candidates = [item for item in by_lot[record.lot_id] if item.type == "receiving"]
            if record.ship_to and not any(_shipment_matches(record, item) for item in candidates):
                gaps.append(TraceabilityGap(
                    gap_type="broken_traceback", lot_id=record.lot_id, cte_id=record.id,
                    detail="Shipping CTE has no matching downstream receiving CTE.",
                ))

    transformation_outputs = {
        record.lot_id for record in chain_ctes if record.type == "transformation"
    }
    for output_lot_id in sorted(transformation_outputs):
        linked_inputs = inputs_by_output.get(output_lot_id, set())
        missing_inputs = sorted(item for item in linked_inputs if item not in by_lot)
        if not linked_inputs or missing_inputs:
            detail = "Transformation output has no input-lot link."
            if missing_inputs:
                detail = f"Transformation input lots have no CTE records: {', '.join(missing_inputs)}."
            gaps.append(TraceabilityGap(
                gap_type="unlinked_transformation", lot_id=output_lot_id,
                detail=detail,
            ))

    # Every non-transformed branch must terminate at an originating CTE.
    for lot_id in sorted(reachable):
        if lot_id in transformation_outputs:
            continue
        if not any(item.type in ORIGIN_TYPES for item in by_lot.get(lot_id, [])):
            gaps.append(TraceabilityGap(
                gap_type="broken_traceback", lot_id=lot_id,
                detail="Traceback branch does not terminate at an originating CTE.",
            ))

    unique = {(gap.gap_type, gap.lot_id, gap.cte_id, gap.detail): gap for gap in gaps}
    ordered_gaps = [unique[key] for key in sorted(unique, key=lambda x: tuple("" if v is None else v for v in x))]
    return ChainResult(
        target_lot_id=target_lot_id,
        lot_ids=sorted(reachable),
        ctes=chain_ctes,
        gaps=ordered_gaps,
    )
