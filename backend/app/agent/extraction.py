"""Normalize partner documents into candidates for deterministic validation."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from ..config import CTE_TYPES, MIN_EXTRACTION_CONFIDENCE, REQUIRED_KDES_BY_CTE
from ..schemas import (
    CTERecord,
    CoolingExtraction,
    ExtractedCTE,
    FirstReceivingExtraction,
    HarvestingExtraction,
    InitialPackingExtraction,
    ReceivingExtraction,
    ShippingExtraction,
    TransformationExtraction,
)
from .ai_client import AIClient, get_ai_client
from ..rules.normalize import normalize_date, normalize_identifier

EXTRACTION_SCHEMAS: dict[str, type[ExtractedCTE]] = {
    "harvesting": HarvestingExtraction,
    "cooling": CoolingExtraction,
    "initial_packing": InitialPackingExtraction,
    "first_receiving": FirstReceivingExtraction,
    "shipping": ShippingExtraction,
    "receiving": ReceivingExtraction,
    "transformation": TransformationExtraction,
}

CANONICAL_KDE_FIELDS = (
    "tlc", "tlc_source", "tlc_source_location", "product_description", "quantity",
    "unit_of_measure", "ship_from", "ship_to", "event_date", "shipment_link_id",
    "reference_doc_type", "reference_doc_number", "location", "input_tlcs", "output_tlc",
)


def extract_cte(
    document: str,
    declared_cte_type: str,
    client: AIClient | None = None,
) -> ExtractedCTE:
    if declared_cte_type not in CTE_TYPES:
        raise ValueError(f"Unsupported declared CTE type: {declared_cte_type}")
    selected = client or get_ai_client()
    extracted = selected.extract(document, declared_cte_type, EXTRACTION_SCHEMAS[declared_cte_type])
    missing_signals = sorted(set(REQUIRED_KDES_BY_CTE[declared_cte_type]) - set(extracted.signals))
    if missing_signals:
        raise ValueError(f"Structured extraction omitted KDE signals: {', '.join(missing_signals)}")
    return extracted


def _accepted(extracted: ExtractedCTE, field: str) -> bool:
    signal = extracted.signals.get(field)
    return bool(signal and signal.present and signal.confidence >= MIN_EXTRACTION_CONFIDENCE)


def to_cte_record(extracted: ExtractedCTE, cte_id: str) -> CTERecord:
    """Gate candidates by signal; never turns confidence into completeness."""
    accepted: dict[str, Any] = {
        field: getattr(extracted, field)
        for field in CANONICAL_KDE_FIELDS
        if _accepted(extracted, field) and getattr(extracted, field) not in (None, [], "")
    }
    for field in ("tlc", "output_tlc"):
        if field in accepted:
            accepted[field] = normalize_identifier(accepted[field], "tlc")
    if "input_tlcs" in accepted:
        accepted["input_tlcs"] = [
            normalized for value in accepted["input_tlcs"]
            if (normalized := normalize_identifier(value, "tlc")) is not None
        ]
    for field in ("tlc_source_location", "ship_from", "ship_to", "location"):
        if field in accepted:
            accepted[field] = normalize_identifier(accepted[field], "location")
    if "shipment_link_id" in accepted:
        accepted["shipment_link_id"] = normalize_identifier(accepted["shipment_link_id"], "shipment_ref")
    if "event_date" in accepted:
        accepted["event_date"] = normalize_date(accepted["event_date"])

    lot_id = normalize_identifier(extracted.lot_id or extracted.output_tlc, "lot") or f"UNRESOLVED-{cte_id}"
    party_id = normalize_identifier(extracted.party_id, "location") or f"UNRESOLVED-{cte_id}"
    return CTERecord(
        id=cte_id,
        type=extracted.type,
        party_id=party_id,
        lot_id=lot_id,
        event_date=accepted.get("event_date"),
        ship_from=accepted.get("ship_from"),
        ship_to=accepted.get("ship_to"),
        shipment_link_id=accepted.get("shipment_link_id"),
        reference_doc_type=accepted.get("reference_doc_type"),
        reference_doc_number=accepted.get("reference_doc_number"),
        kde_payload={key: value for key, value in accepted.items() if key != "shipment_link_id"},
    )
