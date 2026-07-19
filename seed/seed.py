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


def run_phase3_demo() -> dict[str, object]:
    """Run three governed requests entirely in-memory and offline."""
    from datetime import datetime, timedelta, timezone

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from backend.app.agent.ai_client import MockAIClient
    from backend.app.agent.orchestrator import TraceabilityOrchestrator
    from backend.app.audit import audit_events_for
    from backend.app.db import Base
    from backend.app.lifecycle import Approval, TraceabilityRequestService

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, expire_on_commit=False)()
    service = TraceabilityRequestService(session)
    orchestrator = TraceabilityOrchestrator(service, MockAIClient())
    opened = datetime(2026, 7, 10, 8, tzinfo=timezone.utc)

    # (a) Complete lot: ready, human-approved submission, closed.
    ready_ctes, ready_links = load_scenario("ready")
    ready_result = orchestrator.detect_and_evaluate(
        "REQ-READY", "lot-bag", opened, ready_ctes, ready_links, ROMAINE_EXPECTED_ROUTE, opened,
    )
    orchestrator.submit(
        "REQ-READY", ready_result, Approval("qa-director", opened + timedelta(minutes=30)),
        "submit-ready-v1", opened + timedelta(minutes=30),
    )
    orchestrator.close("REQ-READY", opened + timedelta(minutes=31))

    # (b) Missing KDE: approved partner request, corrected data, revalidation,
    # approved submission, closed.
    missing_ctes, missing_links = load_scenario("missing_kde")
    orchestrator.detect_and_evaluate(
        "REQ-REMEDIATE", "lot-bag", opened, missing_ctes, missing_links,
        ROMAINE_EXPECTED_ROUTE, opened,
    )
    missing_cte = next(item for item in missing_ctes if item.id == "receive-distributor")
    kde_draft = orchestrator.request_partner_kdes(
        "REQ-REMEDIATE", "Distributor QA", missing_cte,
        Approval("qa-manager", opened + timedelta(hours=1)),
        "partner-request-v1", opened + timedelta(hours=1),
    )
    corrected_ctes, corrected_links = load_scenario("ready")
    corrected_result = orchestrator.revalidate_after_partner_update(
        "REQ-REMEDIATE", corrected_ctes, corrected_links,
        ROMAINE_EXPECTED_ROUTE, opened + timedelta(hours=2),
    )
    orchestrator.submit(
        "REQ-REMEDIATE", corrected_result,
        Approval("food-safety-director", opened + timedelta(hours=2, minutes=15)),
        "submit-remediated-v1", opened + timedelta(hours=2, minutes=15),
    )
    orchestrator.close("REQ-REMEDIATE", opened + timedelta(hours=2, minutes=16))

    # (c) Transformation gap remains unresolved inside the four-hour horizon.
    broken_ctes, broken_links = load_scenario("unlinked_transformation")
    orchestrator.detect_and_evaluate(
        "REQ-ESCALATE", "lot-bag", opened, broken_ctes, broken_links,
        ROMAINE_EXPECTED_ROUTE, opened,
    )
    escalated = service.get("REQ-ESCALATE")
    service.advance(
        "REQ-ESCALATE", expected_version=escalated.version,
        now=opened + timedelta(hours=21),
    )
    session.commit()

    def request_trace(request_id: str, observed_at: datetime) -> dict[str, object]:
        request = service.get(request_id)
        events = audit_events_for(session, request_id)
        transitions = ["open"] + [
            event.payload["to_state"] for event in events if event.action.startswith("transition:")
        ]
        return {
            "request_id": request.id,
            "target_lot_id": request.target_lot_id,
            "state": request.state,
            "state_trace": transitions,
            "time_remaining_hours": service.time_remaining(request, observed_at).total_seconds() / 3600,
            "audit_events": [
                {"action": event.action, "actor": event.actor, "payload": event.payload}
                for event in events
            ],
        }

    return {
        "ready": request_trace("REQ-READY", opened + timedelta(minutes=31)),
        "remediated": {
            **request_trace("REQ-REMEDIATE", opened + timedelta(hours=2, minutes=16)),
            "kde_request": kde_draft.model_dump(mode="json"),
        },
        "escalated": request_trace("REQ-ESCALATE", opened + timedelta(hours=21)),
    }


if __name__ == "__main__":
    import json

    phase3 = run_phase3_demo()
    traces = [phase3["ready"], phase3["remediated"], phase3["escalated"]]
    ready_within_window = sum("extract_ready" in trace["state_trace"] for trace in traces)
    escalated = sum(trace["state"] == "escalated" for trace in traces)
    kpis = {
        "request_count": len(traces),
        "readiness_within_24h_rate": round(100 * ready_within_window / len(traces), 1),
        "escalation_rate": round(100 * escalated / len(traces), 1),
    }
    print(json.dumps({"phase2": run_phase2_demo(), "phase3": phase3, "kpi_summary": kpis}, indent=2))
