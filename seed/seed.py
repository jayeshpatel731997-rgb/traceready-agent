"""Synthetic romaine scenarios; no proprietary or partner data."""

from copy import deepcopy
from datetime import date

from backend.app.schemas import CTERecord, TransformationLinkRecord

ROMAINE_EXPECTED_ROUTE = (
    "harvesting", "cooling", "initial_packing", "shipping", "receiving",
    "transformation", "shipping", "receiving", "shipping", "receiving",
)


def _payload(tlc: str, location: str, document: str, **extra: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "tlc": tlc,
        "tlc_source": "Farm or processor-assigned",
        "tlc_source_location": location,
        "product_description": "Fresh romaine lettuce",
        "quantity": 100,
        "unit_of_measure": "cases",
        "location": location,
        "reference_doc_type": "ASN",
        "reference_doc_number": document,
    }
    payload.update(extra)
    return payload


def _cte(
    identifier: str, cte_type: str, party: str, lot: str, day: int,
    *, link: str | None = None, ship_from: str | None = None, ship_to: str | None = None,
    payload: dict[str, object] | None = None,
) -> CTERecord:
    document = f"DOC-{identifier.upper()}"
    values = payload or _payload("RAW-001" if lot == "lot-raw" else "BAG-001", party, document)
    return CTERecord(
        id=identifier, type=cte_type, party_id=party, lot_id=lot,
        event_date=date(2026, 7, day), shipment_link_id=link,
        ship_from=ship_from, ship_to=ship_to,
        reference_doc_type="ASN", reference_doc_number=document,
        kde_payload=values,
    )


def fully_traceable_scenario() -> tuple[list[CTERecord], list[TransformationLinkRecord]]:
    raw = "RAW-001"
    bag = "BAG-001"
    ctes = [
        _cte("harvest", "harvesting", "farm", "lot-raw", 1),
        _cte("cool", "cooling", "cooler", "lot-raw", 1),
        _cte("pack", "initial_packing", "farm", "lot-raw", 2),
        _cte("ship-processor", "shipping", "farm", "lot-raw", 3, link="SHIP-001", ship_from="farm", ship_to="processor"),
        _cte("receive-processor", "receiving", "processor", "lot-raw", 3, link="SHIP-001", ship_from="farm", ship_to="processor"),
        _cte("transform", "transformation", "processor", "lot-bag", 4, payload=_payload(
            bag, "processor", "DOC-TRANSFORM", input_tlcs=[raw], output_tlc=bag,
            product_description="Bagged romaine salad",
        )),
        _cte("ship-distributor", "shipping", "processor", "lot-bag", 5, link="SHIP-002", ship_from="processor", ship_to="distributor"),
        _cte("receive-distributor", "receiving", "distributor", "lot-bag", 5, link="SHIP-002", ship_from="processor", ship_to="distributor"),
        _cte("ship-retailer", "shipping", "distributor", "lot-bag", 6, link="SHIP-003", ship_from="distributor", ship_to="retailer"),
        _cte("receive-retailer", "receiving", "retailer", "lot-bag", 6, link="SHIP-003", ship_from="distributor", ship_to="retailer"),
    ]
    return ctes, [TransformationLinkRecord(output_lot_id="lot-bag", input_lot_id="lot-raw")]


def load_scenario(name: str) -> tuple[list[CTERecord], list[TransformationLinkRecord]]:
    ctes, links = fully_traceable_scenario()
    ctes = [item.model_copy(deep=True) for item in ctes]
    links = [item.model_copy(deep=True) for item in links]
    if name == "ready":
        return ctes, links
    if name == "missing_kde":
        target = next(item for item in ctes if item.id == "receive-distributor")
        target.kde_payload.pop("tlc_source")
        return ctes, links
    if name == "unlinked_transformation":
        return ctes, []
    if name == "orphan_receiving":
        return [item for item in ctes if item.id != "ship-distributor"], links
    raise ValueError(f"Unknown scenario: {name}")


def run_phase2_demo() -> dict[str, object]:
    """Headless mock-only extract → deterministic rules → draft demonstration."""
    from pathlib import Path

    from backend.app.agent.ai_client import MockAIClient
    from backend.app.agent.drafting import draft_fda_summary, draft_kde_request
    from backend.app.agent.orchestrator import process_document
    from backend.app.rules.recall_readiness import assess_recall_readiness
    from backend.app.rules.traceability_graph import verify_traceability_chain

    docs = Path(__file__).parent / "docs"
    client = MockAIClient()
    specifications = (
        ("origin_initial_pack.txt", "initial_packing", "extracted-origin"),
        ("shipping_variant.txt", "shipping", "extracted-shipping"),
        ("receiving_variant.txt", "receiving", "extracted-receiving"),
    )
    outcomes = [
        process_document((docs / name).read_text(encoding="utf-8"), cte_type, cte_id, client)
        for name, cte_type, cte_id in specifications
    ]
    records = [outcome.cte for outcome in outcomes]
    chain = verify_traceability_chain("RAW-900", records)
    readiness = assess_recall_readiness(
        "RAW-900", records, expected_route=("initial_packing", "shipping", "receiving")
    )
    summary = draft_fda_summary("RAW-900", readiness, client)

    missing = process_document(
        (docs / "missing_tlc_source.txt").read_text(encoding="utf-8"),
        "receiving", "extracted-missing", client,
    )
    request = draft_kde_request("Distributor QA", missing.cte, missing.validation, client)
    result = {
        "lot_outcomes": {
            "RAW-900": "ready" if readiness.ready else "not_ready",
            "BAG-001": "missing_kde" if not missing.validation.complete else "complete",
        },
        "normalized_pair": {
            "shipping": records[1].model_dump(mode="json"),
            "receiving": records[2].model_dump(mode="json"),
            "chain_gaps": [gap.model_dump() for gap in chain.gaps],
        },
        "ready_lot": readiness.model_dump(mode="json"),
        "kde_request": request.model_dump(mode="json"),
        "fda_summary": summary.model_dump(mode="json"),
    }
    return result


if __name__ == "__main__":
    import json

    print(json.dumps(run_phase2_demo(), indent=2))
