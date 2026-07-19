from pathlib import Path

from backend.app.agent.ai_client import MOCK_EXTRACTIONS, MockAIClient, get_ai_client
from backend.app.agent.extraction import extract_cte, to_cte_record
from backend.app.rules.kde_completeness import validate_kdes
from backend.app.rules.traceability_graph import verify_traceability_chain

DOCS = Path(__file__).parents[1] / "seed" / "docs"


def _extract(filename: str, cte_type: str):
    return extract_cte((DOCS / filename).read_text(encoding="utf-8"), cte_type, MockAIClient())


def test_every_committed_fixture_has_a_canned_structured_extraction() -> None:
    fixture_files = list(DOCS.glob("*.txt"))
    assert fixture_files
    for path in fixture_files:
        text = path.read_text(encoding="utf-8")
        marker = next(line.split(":", 1)[1].strip() for line in text.splitlines() if line.startswith("MOCK_FIXTURE:"))
        expected = MOCK_EXTRACTIONS[marker]
        extracted = extract_cte(text, expected["type"], MockAIClient())
        assert extracted.type == expected["type"]
        assert extracted.signals
        actual = extracted.model_dump(mode="json")
        for field, value in expected.items():
            if field != "signals":
                expected_value = value.isoformat() if hasattr(value, "isoformat") else value
                assert actual[field] == expected_value


def test_mismatched_labels_and_formats_normalize_to_deterministic_match() -> None:
    shipping = to_cte_record(_extract("shipping_variant.txt", "shipping"), "ship-normalized")
    receiving = to_cte_record(_extract("receiving_variant.txt", "receiving"), "receive-normalized")
    assert shipping.lot_id == receiving.lot_id == "RAW-900"
    assert shipping.shipment_link_id == receiving.shipment_link_id == "LOAD-77"
    assert shipping.ship_from == receiving.ship_from == "FARM-A"
    assert shipping.ship_to == receiving.ship_to == "PROCESSOR-B"
    assert shipping.event_date == receiving.event_date
    assert verify_traceability_chain("RAW-900", [shipping, receiving]).gaps
    assert not any(gap.gap_type == "orphan_receiving" for gap in verify_traceability_chain("RAW-900", [shipping, receiving]).gaps)


def test_missing_kde_remains_flagged_and_fails_deterministic_validation() -> None:
    extracted = _extract("missing_tlc_source.txt", "receiving")
    assert not extracted.signals["tlc_source"].present
    record = to_cte_record(extracted, "missing-source")
    result = validate_kdes(record)
    assert not result.complete
    assert result.missing == ["tlc_source"]


def test_low_confidence_candidate_is_withheld_from_deterministic_record() -> None:
    extracted = _extract("shipping_variant.txt", "shipping")
    extracted.signals["tlc_source"].confidence = 0.50
    record = to_cte_record(extracted, "low-confidence")
    assert extracted.tlc_source == "Farm A"
    assert "tlc_source" not in record.kde_payload
    assert "tlc_source" in validate_kdes(record).missing


def test_no_key_selects_mock_client(monkeypatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert isinstance(get_ai_client(), MockAIClient)


def test_declared_cte_type_cannot_be_changed_by_mock() -> None:
    document = (DOCS / "shipping_variant.txt").read_text(encoding="utf-8")
    try:
        extract_cte(document, "receiving", MockAIClient())
    except ValueError as error:
        assert "Declared CTE type" in str(error)
    else:
        raise AssertionError("Declared type mismatch must be rejected")
