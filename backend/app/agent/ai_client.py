"""Mock-first structured-output client boundary."""

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from copy import deepcopy
from typing import Any, TypeVar

from pydantic import BaseModel

from ..config import OPENAI_MODEL
from ..schemas import ExtractedCTE, KDESignal, NarrativeOnly

SchemaT = TypeVar("SchemaT", bound=BaseModel)


def _signals(labels: dict[str, str], missing: tuple[str, ...] = ()) -> dict[str, KDESignal]:
    result = {name: KDESignal(present=True, confidence=0.99, source_label=label) for name, label in labels.items()}
    for name in missing:
        result[name] = KDESignal(present=False, confidence=0.0, source_label=None)
    return result


class AIClient(ABC):
    @abstractmethod
    def extract(self, document: str, declared_cte_type: str, schema: type[SchemaT]) -> SchemaT:
        raise NotImplementedError

    @abstractmethod
    def narrative(self, purpose: str, facts: dict[str, Any]) -> str:
        raise NotImplementedError


class MockAIClient(AIClient):
    """Deterministic canned outputs keyed only to committed synthetic fixtures."""

    def extract(self, document: str, declared_cte_type: str, schema: type[SchemaT]) -> SchemaT:
        marker = next((line.split(":", 1)[1].strip() for line in document.splitlines() if line.startswith("MOCK_FIXTURE:")), None)
        if not marker or marker not in MOCK_EXTRACTIONS:
            raise ValueError("MockAIClient accepts only committed MOCK_FIXTURE documents")
        values = deepcopy(MOCK_EXTRACTIONS[marker])
        if values["type"] != declared_cte_type:
            raise ValueError("Declared CTE type does not match the fixture contract")
        return schema.model_validate(values)

    def narrative(self, purpose: str, facts: dict[str, Any]) -> str:
        if purpose == "kde_request":
            gaps = [*facts["missing_kdes"], *facts["invalid_kdes"]]
            listed = "; ".join(gaps) if gaps else "none"
            return (
                f"Please provide corrected traceability information for CTE {facts['cte_id']} "
                f"and lot {facts['lot_id']}. Required KDE corrections: {listed}."
            )
        if purpose == "fda_summary":
            state = "ready" if facts["ready"] else "not ready"
            gaps = facts["blocking_gaps"]
            suffix = f" Blocking gaps: {'; '.join(gaps)}." if gaps else " No blocking gaps were identified."
            return (
                f"Draft FDA cover summary for lot {facts['target_lot']}: {state}; "
                f"the sortable extract contains {facts['extract_row_count']} rows.{suffix}"
            )
        raise ValueError(f"Unsupported narrative purpose: {purpose}")


class OpenAIClient(AIClient):
    """Dormant real adapter; instantiated only when OPENAI_API_KEY is supplied."""

    def __init__(self, model: str = OPENAI_MODEL) -> None:
        from openai import OpenAI

        self._client = OpenAI()
        self._model = model

    def extract(self, document: str, declared_cte_type: str, schema: type[SchemaT]) -> SchemaT:
        response = self._client.responses.parse(
            model=self._model,
            input=[
                {"role": "system", "content": EXTRACTION_SYSTEM_PROMPT},
                {"role": "user", "content": f"Declared CTE type: {declared_cte_type}\n\nDocument:\n{document}"},
            ],
            text_format=schema,
        )
        parsed = response.output_parsed
        if parsed is None:
            raise ValueError("OpenAI response did not contain parsed structured output")
        return parsed

    def narrative(self, purpose: str, facts: dict[str, Any]) -> str:
        response = self._client.responses.parse(
            model=self._model,
            input=[
                {"role": "system", "content": NARRATIVE_SYSTEM_PROMPT},
                {"role": "user", "content": f"Purpose: {purpose}\nDeterministic facts: {facts!r}"},
            ],
            text_format=NarrativeOnly,
        )
        parsed = response.output_parsed
        if parsed is None:
            raise ValueError("OpenAI response did not contain a narrative")
        return parsed.body


def get_ai_client() -> AIClient:
    return OpenAIClient() if os.getenv("OPENAI_API_KEY") else MockAIClient()


EXTRACTION_SYSTEM_PROMPT = """Extract only facts present in the partner document into the supplied schema.
The declared CTE type is authoritative. Return each extracted value faithfully as written; deterministic application code handles identifier and date canonicalization. Never infer record matches, completeness, chain continuity, or recall readiness. Never fabricate a missing value. For every KDE, report whether it is present and a confidence from 0 to 1; preserve low-confidence candidates but flag them."""

NARRATIVE_SYSTEM_PROMPT = """Return only a concise narrative body. Use every deterministic fact exactly as supplied. Do not change, add, omit, or decide any TLC, date, KDE name, count, gap, or readiness state. The output is a draft and performs no external action."""


MOCK_EXTRACTIONS: dict[str, dict[str, Any]] = {
    "origin_initial_pack": {
        "type": "initial_packing", "party_id": "farm-a", "lot_id": "RAW-900", "tlc": "RAW-900",
        "tlc_source": "Farm A", "tlc_source_location": "farm-a", "product_description": "Romaine lettuce heads",
        "quantity": 100, "unit_of_measure": "cases", "location": "farm-a", "event_date": "2026-07-07",
        "reference_doc_type": "PACK_RECORD", "reference_doc_number": "PK-900",
        "signals": _signals({"tlc":"Trace Code","tlc_source":"Packed At","tlc_source_location":"Packed At","product_description":"Commodity","quantity":"Count","unit_of_measure":"Count","location":"Packed At","event_date":"Finished","reference_doc_type":"Pack Ref","reference_doc_number":"Pack Ref"}),
    },
    "shipping_variant": {
        "type": "shipping", "party_id": "FARM-A", "lot_id": "raw-900", "tlc": "raw-900",
        "tlc_source": "Farm A", "tlc_source_location": "FARM-A", "product_description": "Romaine Lettuce Heads",
        "quantity": 100, "unit_of_measure": "CS", "ship_from": "FARM-A", "ship_to": "PROCESSOR-B",
        "event_date": "07/08/2026", "shipment_link_id": "load 77", "reference_doc_type": "BOL",
        "reference_doc_number": "0042",
        "signals": _signals({"tlc":"Lot Code","tlc_source":"Code Owner","tlc_source_location":"Origin Facility","product_description":"Item Desc","quantity":"Qty","unit_of_measure":"Pack UOM","ship_from":"Origin Facility","ship_to":"Destination","event_date":"Shipped","shipment_link_id":"Load Ref","reference_doc_type":"BOL","reference_doc_number":"BOL"}),
    },
    "receiving_variant": {
        "type": "receiving", "party_id": "processor-b", "lot_id": "RAW 900", "tlc": "RAW 900",
        "tlc_source": "FARM A", "tlc_source_location": "farm-a", "product_description": "romaine lettuce heads",
        "quantity": 100, "unit_of_measure": "cases", "ship_from": "farm-a", "ship_to": "processor-b",
        "event_date": "2026.07.08", "shipment_link_id": "LOAD-77", "reference_doc_type": "RECEIPT",
        "reference_doc_number": "REC-88",
        "signals": _signals({"tlc":"Trace Lot","tlc_source":"Lot Assigned By","tlc_source_location":"From Loc","product_description":"Received Item","quantity":"Received Qty","unit_of_measure":"Units","ship_from":"From Loc","ship_to":"Received At","event_date":"Receipt Dt","shipment_link_id":"Inbound Ref","reference_doc_type":"Receipt","reference_doc_number":"Receipt"}),
    },
    "missing_tlc_source": {
        "type": "receiving", "party_id": "distributor", "lot_id": "BAG-001", "tlc": "BAG-001",
        "tlc_source": None, "tlc_source_location": "processor", "product_description": "Bagged romaine salad",
        "quantity": 100, "unit_of_measure": "cases", "ship_from": "processor", "ship_to": "distributor",
        "event_date": "2026-07-05", "shipment_link_id": "SHIP-002", "reference_doc_type": "INVOICE",
        "reference_doc_number": "INV-MISSING-1",
        "signals": _signals({"tlc":"Lot","tlc_source_location":"Source Facility","product_description":"Item","quantity":"Qty","unit_of_measure":"UOM","ship_from":"From","ship_to":"Deliver To","event_date":"Received","shipment_link_id":"Load","reference_doc_type":"Invoice","reference_doc_number":"Invoice"}, ("tlc_source",)),
    },
    "sample_asn": {
        "type": "shipping", "party_id": "processor", "lot_id": "BAG-001", "tlc": "BAG-001",
        "tlc_source": "Processor", "tlc_source_location": "processor", "product_description": "Bagged romaine salad",
        "quantity": 100, "unit_of_measure": "cases", "ship_from": "processor", "ship_to": "distributor",
        "event_date": "2026-07-05", "shipment_link_id": "SHIP-002", "reference_doc_type": "ASN",
        "reference_doc_number": "DOC-SHIP-DISTRIBUTOR",
        "signals": _signals({"tlc":"Lot","tlc_source":"synthetic fixture","tlc_source_location":"From","product_description":"Product","quantity":"Quantity","unit_of_measure":"Quantity","ship_from":"From","ship_to":"To","event_date":"Ship date","shipment_link_id":"ASN","reference_doc_type":"ASN","reference_doc_number":"ASN"}),
    },
    "sample_invoice": {
        "type": "receiving", "party_id": "retailer", "lot_id": "BAG-001", "tlc": "BAG-001",
        "tlc_source": "Processor", "tlc_source_location": "processor", "product_description": "Bagged romaine salad",
        "quantity": 100, "unit_of_measure": "cases", "ship_from": "distributor", "ship_to": "retailer",
        "event_date": "2026-07-06", "shipment_link_id": "SHIP-003", "reference_doc_type": "INVOICE",
        "reference_doc_number": "INV-RETAIL-001",
        "signals": _signals({"tlc":"Lot","tlc_source":"synthetic fixture","tlc_source_location":"synthetic fixture","product_description":"synthetic fixture","quantity":"line quantity","unit_of_measure":"line quantity","ship_from":"Seller","ship_to":"Recipient","event_date":"Receipt date","shipment_link_id":"synthetic fixture","reference_doc_type":"Invoice","reference_doc_number":"Invoice"}),
    },
    "sample_packing_list": {
        "type": "transformation", "party_id": "processor", "lot_id": "BAG-001", "tlc": "BAG-001",
        "tlc_source": "Processor", "tlc_source_location": "processor", "product_description": "Bagged romaine salad",
        "quantity": 100, "unit_of_measure": "cases", "location": "processor", "event_date": "2026-07-04",
        "input_tlcs": ["RAW-001"], "output_tlc": "BAG-001", "reference_doc_type": "PACKING_LIST",
        "reference_doc_number": "DOC-TRANSFORM",
        "signals": _signals({"input_tlcs":"Input lot","output_tlc":"Output lot","tlc_source":"synthetic fixture","tlc_source_location":"synthetic fixture","product_description":"Product","quantity":"Quantity","unit_of_measure":"Quantity","location":"synthetic fixture","event_date":"Date","reference_doc_type":"Packing list","reference_doc_number":"Packing list"}),
    },
}
