from datetime import date

from backend.app.rules.normalize import normalize_date, normalize_identifier


def test_mismatched_identifiers_normalize_without_ai() -> None:
    assert normalize_identifier("raw-900", "tlc") == "RAW-900"
    assert normalize_identifier("RAW 900", "tlc") == "RAW-900"
    assert normalize_identifier("load 77", "shipment_ref") == "LOAD-77"
    assert normalize_identifier("LOAD-77", "shipment_ref") == "LOAD-77"
    assert normalize_identifier("FARM-A", "location") == "FARM-A"
    assert normalize_identifier("farm-a", "location") == "FARM-A"


def test_distinct_reference_does_not_collapse() -> None:
    assert normalize_identifier("LOAD-78", "shipment_ref") != normalize_identifier("LOAD-77", "shipment_ref")


def test_unknown_punctuation_is_preserved_to_avoid_false_match() -> None:
    assert normalize_identifier("LOAD#77", "shipment_ref") == "LOAD#77"
    assert normalize_identifier("LOAD#77", "shipment_ref") != normalize_identifier("LOAD-77", "shipment_ref")


def test_dates_use_only_explicit_formats() -> None:
    expected = date(2026, 7, 8)
    assert normalize_date("2026-07-08") == expected
    assert normalize_date("2026.07.08") == expected
    assert normalize_date("07/08/2026") == expected
    assert normalize_date("08-07-2026") is None


def test_blank_identifier_is_missing() -> None:
    assert normalize_identifier("  ", "tlc") is None
