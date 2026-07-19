from backend.app.rules.traceability_graph import verify_traceability_chain
from backend.app.schemas import TransformationLinkRecord
from seed.seed import load_scenario


def _gap_types(name: str) -> set[str]:
    ctes, links = load_scenario(name)
    return {gap.gap_type for gap in verify_traceability_chain("lot-bag", ctes, links).gaps}


def test_unbroken_chain_traces_both_directions() -> None:
    ctes, links = load_scenario("ready")
    result = verify_traceability_chain("lot-bag", ctes, links)
    assert result.lot_ids == ["lot-bag", "lot-raw"]
    assert {item.id for item in result.ctes} == {item.id for item in ctes}
    assert result.gaps == []


def test_orphan_receiving_is_flagged() -> None:
    assert "orphan_receiving" in _gap_types("orphan_receiving")


def test_unlinked_transformation_is_flagged() -> None:
    assert "unlinked_transformation" in _gap_types("unlinked_transformation")


def test_valid_transformation_links_output_to_input() -> None:
    ctes, links = load_scenario("ready")
    result = verify_traceability_chain("lot-bag", ctes, links)
    assert "lot-raw" in result.lot_ids
    assert not any(gap.gap_type == "unlinked_transformation" for gap in result.gaps)


def test_cycle_is_safe_and_deterministic() -> None:
    ctes, links = load_scenario("ready")
    links.append(TransformationLinkRecord(output_lot_id="lot-raw", input_lot_id="lot-bag"))
    first = verify_traceability_chain("lot-bag", ctes, links).model_dump_json()
    second = verify_traceability_chain("lot-bag", ctes, reversed(links)).model_dump_json()
    assert first == second
