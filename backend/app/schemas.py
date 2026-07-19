"""Typed deterministic-core inputs and outputs."""

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class CTERecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    type: str
    party_id: str
    lot_id: str
    event_date: date | None
    ship_from: str | None = None
    ship_to: str | None = None
    shipment_link_id: str | None = None
    reference_doc_type: str | None = None
    reference_doc_number: str | None = None
    kde_payload: dict[str, Any] = Field(default_factory=dict)


class TransformationLinkRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    output_lot_id: str
    input_lot_id: str


class KDEValidationResult(BaseModel):
    complete: bool
    missing: list[str] = Field(default_factory=list)
    invalid: list[str] = Field(default_factory=list)


GapType = Literal[
    "missing_kde",
    "orphan_receiving",
    "unlinked_transformation",
    "broken_traceback",
]


class TraceabilityGap(BaseModel):
    gap_type: GapType
    lot_id: str
    cte_id: str | None = None
    detail: str


class ChainResult(BaseModel):
    target_lot_id: str
    lot_ids: list[str]
    ctes: list[CTERecord]
    gaps: list[TraceabilityGap]


class RecallReadinessResult(BaseModel):
    ready: bool
    blocking_gaps: list[TraceabilityGap]
    extract_rows: list[dict[str, Any]]


class KDESignal(BaseModel):
    present: bool
    confidence: float = Field(ge=0.0, le=1.0)
    source_label: str | None = None


class ExtractedCTE(BaseModel):
    """Raw extracted candidates. This type contains no compliance decision."""

    type: str
    party_id: str | None = None
    lot_id: str | None = None
    tlc: str | None = None
    tlc_source: str | None = None
    tlc_source_location: str | None = None
    product_description: str | None = None
    quantity: float | None = None
    unit_of_measure: str | None = None
    ship_from: str | None = None
    ship_to: str | None = None
    event_date: str | date | None = None
    shipment_link_id: str | None = None
    reference_doc_type: str | None = None
    reference_doc_number: str | None = None
    location: str | None = None
    input_tlcs: list[str] = Field(default_factory=list)
    output_tlc: str | None = None
    signals: dict[str, KDESignal] = Field(default_factory=dict)


class ShippingExtraction(ExtractedCTE):
    type: Literal["shipping"] = "shipping"


class ReceivingExtraction(ExtractedCTE):
    type: Literal["receiving"] = "receiving"


class TransformationExtraction(ExtractedCTE):
    type: Literal["transformation"] = "transformation"


class HarvestingExtraction(ExtractedCTE):
    type: Literal["harvesting"] = "harvesting"


class CoolingExtraction(ExtractedCTE):
    type: Literal["cooling"] = "cooling"


class InitialPackingExtraction(ExtractedCTE):
    type: Literal["initial_packing"] = "initial_packing"


class FirstReceivingExtraction(ExtractedCTE):
    type: Literal["first_receiving"] = "first_receiving"


class NarrativeOnly(BaseModel):
    body: str = Field(min_length=1)


class KDERequest(BaseModel):
    status: Literal["draft"] = "draft"
    partner: str
    cte_id: str
    lot_id: str
    missing_kdes: list[str]
    invalid_kdes: list[str]
    narrative_body: str


class FDASummary(BaseModel):
    status: Literal["draft"] = "draft"
    target_lot: str
    ready: bool
    extract_row_count: int
    blocking_gaps: list[str]
    narrative_body: str
