from seed.seed import run_phase3_demo


def test_gap_request_revalidate_submit_trace_and_approvals() -> None:
    demo = run_phase3_demo()
    remediated = demo["remediated"]
    assert remediated["state_trace"] == [
        "open",
        "gathering",
        "gaps_blocking",
        "partner_kde_requested",
        "gathering",
        "extract_ready",
        "submitted",
        "closed",
    ]
    assert remediated["kde_request"]["missing_kdes"] == ["tlc_source"]
    submitted = [event for event in remediated["audit_events"] if event["action"] == "fda_extract_submitted"]
    assert len(submitted) == 1
    assert submitted[0]["actor"] == "food-safety-director"
    assert submitted[0]["payload"]["approved_by"] == "food-safety-director"
    assert submitted[0]["payload"]["approved_at"]


def test_ready_and_escalated_demo_paths() -> None:
    demo = run_phase3_demo()
    assert demo["ready"]["state_trace"] == ["open", "gathering", "extract_ready", "submitted", "closed"]
    assert demo["escalated"]["state_trace"] == ["open", "gathering", "gaps_blocking", "escalated"]
    assert demo["escalated"]["time_remaining_hours"] == 3


def test_every_submitted_transition_has_attributable_approval() -> None:
    demo = run_phase3_demo()
    for trace in (demo["ready"], demo["remediated"]):
        transitions = [
            event for event in trace["audit_events"]
            if event["action"].endswith("->submitted")
        ]
        assert len(transitions) == 1
        assert transitions[0]["actor"] != "system"
        assert transitions[0]["payload"]["approved_by"]
        assert transitions[0]["payload"]["approved_at"]
