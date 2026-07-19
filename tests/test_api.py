from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from backend.app.api import create_app

NOW = datetime(2026, 7, 19, 12, tzinfo=timezone.utc)


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(lambda: NOW))


def _request(client: TestClient, request_id: str) -> dict:
    response = client.get(f"/requests/{request_id}")
    assert response.status_code == 200
    return response.json()


def _approval(version: int, *, approver: str = "qa-director", key: str = "action-v1") -> dict:
    return {
        "approved_by": approver,
        "approved_at": NOW.isoformat(),
        "idempotency_key": key,
        "expected_version": version,
    }


def test_queue_and_detail_expose_governed_state(client: TestClient) -> None:
    queue = client.get("/requests").json()
    assert len(queue) == 3
    assert all("time_remaining_seconds" in item and "version" in item for item in queue)
    detail = _request(client, "REQ-GAPS")
    assert detail["state"] == "gaps_blocking"
    assert detail["chain"]["ctes"]
    assert detail["kde_validations"]
    assert detail["gaps"]
    assert detail["recall_readiness"]["ready"] is False
    assert detail["recall_readiness"]["extract_rows"]
    assert detail["drafts"]["partner_kde_request"]["status"] == "draft"
    assert detail["drafts"]["fda_summary"]["status"] == "draft"
    assert detail["audit"]


def test_request_kdes_requires_human_approval(client: TestClient) -> None:
    detail = _request(client, "REQ-GAPS")
    missing = client.post("/requests/REQ-GAPS/request-kdes", json={
        "partner": "Distributor QA",
        "idempotency_key": "partner-v1",
        "expected_version": detail["version"],
        "approved_at": NOW.isoformat(),
    })
    assert missing.status_code == 422

    reserved = client.post("/requests/REQ-GAPS/request-kdes", json={
        **_approval(detail["version"], approver="system", key="partner-v1"),
        "partner": "Distributor QA",
    })
    assert reserved.status_code == 403
    assert _request(client, "REQ-GAPS")["state"] == "gaps_blocking"


def test_valid_partner_approval_is_attributed(client: TestClient) -> None:
    detail = _request(client, "REQ-GAPS")
    response = client.post("/requests/REQ-GAPS/request-kdes", json={
        **_approval(detail["version"], approver="qa-manager", key="partner-v1"),
        "partner": "Distributor QA",
    })
    assert response.status_code == 200
    assert response.json()["request"]["state"] == "partner_kde_requested"
    audit = client.get("/requests/REQ-GAPS/audit").json()
    sent = [event for event in audit if event["action"] == "partner_kde_request_sent"]
    assert len(sent) == 1
    assert sent[0]["actor"] == "qa-manager"


def test_submit_rejects_missing_reserved_future_and_predated_approval(client: TestClient) -> None:
    detail = _request(client, "REQ-READY")
    path = "/requests/REQ-READY/submit"
    assert client.post(path, json={
        "idempotency_key": "submit-v1",
        "expected_version": detail["version"],
        "approved_at": NOW.isoformat(),
    }).status_code == 422
    assert client.post(path, json=_approval(detail["version"], approver="automation")).status_code == 403
    assert client.post(path, json={
        **_approval(detail["version"], key="future"),
        "approved_at": (NOW + timedelta(minutes=1)).isoformat(),
    }).status_code == 403
    assert client.post(path, json={
        **_approval(detail["version"], key="predated"),
        "approved_at": (NOW - timedelta(hours=3)).isoformat(),
    }).status_code == 403
    assert _request(client, "REQ-READY")["state"] == "extract_ready"


def test_double_submit_is_idempotent_and_audited_once(client: TestClient) -> None:
    detail = _request(client, "REQ-READY")
    body = _approval(detail["version"], approver="food-safety-director", key="submit-v1")
    first = client.post("/requests/REQ-READY/submit", json=body)
    assert first.status_code == 200
    assert first.json()["changed"] is True
    assert first.json()["request"]["state"] == "submitted"
    second = client.post("/requests/REQ-READY/submit", json=body)
    assert second.status_code == 200
    assert second.json()["changed"] is False
    audit = client.get("/requests/REQ-READY/audit").json()
    submitted = [event for event in audit if event["action"] == "fda_extract_submitted"]
    assert len(submitted) == 1
    assert submitted[0]["actor"] == "food-safety-director"


def test_illegal_transition_and_stale_version_return_409(client: TestClient) -> None:
    ready = _request(client, "REQ-READY")
    illegal = client.post("/requests/REQ-READY/request-kdes", json={
        **_approval(ready["version"], key="partner-illegal"),
        "partner": "Distributor QA",
    })
    assert illegal.status_code == 409

    gaps = _request(client, "REQ-GAPS")
    stale = client.post("/requests/REQ-GAPS/request-kdes", json={
        **_approval(gaps["version"] - 1, key="partner-stale"),
        "partner": "Distributor QA",
    })
    assert stale.status_code == 409


def test_advance_uses_clock_but_cannot_submit(client: TestClient) -> None:
    ready = _request(client, "REQ-READY")
    response = client.post(
        "/requests/REQ-READY/advance", json={"expected_version": ready["version"]},
    )
    assert response.status_code == 200
    assert response.json()["changed"] is False
    assert response.json()["request"]["state"] == "extract_ready"


def test_kpis_match_seeded_demo(client: TestClient) -> None:
    kpis = client.get("/kpis").json()
    assert kpis["request_count"] == 3
    assert kpis["readiness_within_24h_rate"] == 33.3
    assert kpis["escalation_rate"] == 33.3
    assert kpis["average_time_to_ready_seconds"] == 5400.0
    assert kpis["target_lots_recall_ready_rate"] == 33.3
    assert kpis["gaps_by_type"]["missing_kde"] == 1
    assert kpis["gaps_by_type"]["unlinked_transformation"] == 1


def test_audit_route_is_read_only_and_no_generic_transition_route_exists(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()
    assert set(schema["paths"]["/requests/{request_id}/audit"]) == {"get"}
    assert all("transition" not in path for path in schema["paths"])


def test_no_endpoint_path_submits_without_attributable_human(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()
    submission_paths = [path for path in schema["paths"] if path.endswith("/submit")]
    assert submission_paths == ["/requests/{request_id}/submit"]
    ready = _request(client, "REQ-READY")
    refused = client.post("/requests/REQ-READY/submit", json=_approval(
        ready["version"], approver="ai", key="self-approval",
    ))
    assert refused.status_code == 403
    assert _request(client, "REQ-READY")["state"] == "extract_ready"
