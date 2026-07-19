from backend.app.rules.recall_readiness import assess_recall_readiness
from seed.seed import ROMAINE_EXPECTED_ROUTE, load_scenario


def _assess(name: str):
    ctes, links = load_scenario(name)
    return assess_recall_readiness("lot-bag", ctes, links, ROMAINE_EXPECTED_ROUTE)


def test_fully_traceable_lot_is_ready_with_sorted_extract() -> None:
    result = _assess("ready")
    assert result.ready
    assert len(result.extract_rows) == 10
    sort_keys = [(row["event_date"], row["cte_type"], row["cte_id"]) for row in result.extract_rows]
    assert sort_keys == sorted(sort_keys)
    assert {row["lot_id"] for row in result.extract_rows} == {"lot-raw", "lot-bag"}


def test_missing_kde_blocks_readiness() -> None:
    result = _assess("missing_kde")
    assert not result.ready
    assert any(gap.gap_type == "missing_kde" and "tlc_source" in gap.detail for gap in result.blocking_gaps)


def test_broken_link_blocks_readiness() -> None:
    result = _assess("unlinked_transformation")
    assert not result.ready
    assert any(gap.gap_type == "unlinked_transformation" for gap in result.blocking_gaps)


def test_golden_file_determinism_same_inputs_same_outputs() -> None:
    first = _assess("ready").model_dump_json()
    second = _assess("ready").model_dump_json()
    assert first == second


def test_expected_route_prevents_silently_truncated_chain() -> None:
    ctes, links = load_scenario("ready")
    result = assess_recall_readiness(
        "lot-bag", [item for item in ctes if item.type != "cooling"], links, ROMAINE_EXPECTED_ROUTE
    )
    assert not result.ready
    assert any("cooling" in gap.detail for gap in result.blocking_gaps)
