from seed.seed import run_phase2_demo


def test_headless_demo_runs_end_to_end_on_mock(monkeypatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    result = run_phase2_demo()
    assert result["lot_outcomes"] == {"RAW-900": "ready", "BAG-001": "missing_kde"}
    pair = result["normalized_pair"]
    assert pair["shipping"]["shipment_link_id"] == pair["receiving"]["shipment_link_id"] == "LOAD-77"
    assert pair["shipping"]["lot_id"] == pair["receiving"]["lot_id"] == "RAW-900"
    assert pair["shipping"]["ship_from"] == pair["receiving"]["ship_from"] == "FARM-A"
    assert not any(gap["gap_type"] == "orphan_receiving" for gap in pair["chain_gaps"])
    assert result["ready_lot"]["ready"]
    assert result["kde_request"]["missing_kdes"] == ["tlc_source"]
    assert result["kde_request"]["status"] == "draft"
    assert result["fda_summary"]["status"] == "draft"
