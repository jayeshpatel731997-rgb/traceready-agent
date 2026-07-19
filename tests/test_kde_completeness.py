import json
from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.app.config import REQUIRED_KDES_BY_CTE
from backend.app.rules.kde_completeness import validate_kdes
from backend.app.schemas import CTERecord
from seed.seed import load_scenario


def _record() -> CTERecord:
    records, _ = load_scenario("ready")
    return next(item for item in records if item.type == "shipping")


def test_complete_cte_passes() -> None:
    assert validate_kdes(_record()).complete


@pytest.mark.parametrize(
    "field",
    ["tlc", "tlc_source", "tlc_source_location", "product_description", "quantity", "unit_of_measure"],
)
def test_each_missing_payload_kde_is_flagged(field: str) -> None:
    record = _record()
    record.kde_payload.pop(field)
    result = validate_kdes(record)
    assert not result.complete
    assert field in result.missing


@pytest.mark.parametrize(
    ("field", "value"),
    [("tlc", "bad space"), ("quantity", 0), ("unit_of_measure", " "), ("tlc_source_location", "")],
)
def test_invalid_required_kde_is_flagged(field: str, value: object) -> None:
    record = _record()
    record.kde_payload[field] = value
    result = validate_kdes(record)
    assert field in result.invalid or field in result.missing


def test_non_required_kde_is_not_demanded() -> None:
    record = _record()
    assert "input_tlcs" not in REQUIRED_KDES_BY_CTE["shipping"]
    assert "input_tlcs" not in validate_kdes(record).missing


@pytest.mark.parametrize(
    "field",
    [field for field in REQUIRED_KDES_BY_CTE["shipping"] if field != "event_date"],
)
def test_every_shipping_requirement_can_be_reported_missing(field: str) -> None:
    record = _record()
    record.kde_payload.pop(field, None)
    if field in {"ship_from", "ship_to", "reference_doc_type", "reference_doc_number"}:
        setattr(record, field, None)
    assert field in validate_kdes(record).missing


def test_invalid_event_date_is_rejected_at_typed_input_boundary() -> None:
    values = _record().model_dump()
    values["event_date"] = "not-a-date"
    with pytest.raises(ValidationError):
        CTERecord.model_validate(values)


def test_all_supported_profiles_have_valid_ready_ctes() -> None:
    records, _ = load_scenario("ready")
    assert all(validate_kdes(record, "baseline").complete for record in records)
    assert all(validate_kdes(record, "romaine_demo").complete for record in records)


def test_labeled_fixture_accuracy_is_at_least_90_percent() -> None:
    path = Path(__file__).parent / "data" / "labeled_ctes.json"
    labeled = json.loads(path.read_text(encoding="utf-8"))
    assert len(labeled) >= 40
    correct = 0
    for example in labeled:
        predicted = validate_kdes(CTERecord.model_validate(example["cte"])).complete
        correct += predicted == example["expected_complete"]
    accuracy = correct / len(labeled)
    assert accuracy >= 0.90, f"accuracy={accuracy:.1%}"
