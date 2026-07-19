from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.audit import audit_events_for
from backend.app.db import Base
from backend.app.lifecycle import (
    ALLOWED_TRANSITIONS,
    CLOSED,
    ESCALATED,
    EXTRACT_READY,
    GAPS_BLOCKING,
    GATHERING,
    OPEN,
    PARTNER_KDE_REQUESTED,
    SUBMITTED,
    Approval,
    ApprovalRequired,
    ConcurrencyConflict,
    IllegalTransition,
    TraceabilityRequestService,
)
from backend.app.models import AuditEvent

NOW = datetime(2026, 7, 10, 8, tzinfo=timezone.utc)


@pytest.fixture
def service():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, expire_on_commit=False)()
    yield TraceabilityRequestService(session)
    session.close()


def _open(service: TraceabilityRequestService, identifier: str = "REQ-1"):
    return service.open_request(identifier, "lot-bag", NOW)


def _move(service, request, target, *, approval=False, key=None, at=NOW):
    return service.transition(
        request.id,
        target,
        expected_version=request.version,
        now=at,
        approval=Approval("human-approver", at) if approval else None,
        idempotency_key=key,
    )[0]


def test_transition_map_is_explicit() -> None:
    assert ALLOWED_TRANSITIONS == {
        OPEN: frozenset({GATHERING, ESCALATED}),
        GATHERING: frozenset({GAPS_BLOCKING, EXTRACT_READY, ESCALATED}),
        GAPS_BLOCKING: frozenset({PARTNER_KDE_REQUESTED, ESCALATED}),
        PARTNER_KDE_REQUESTED: frozenset({GATHERING, ESCALATED}),
        EXTRACT_READY: frozenset({SUBMITTED, CLOSED}),
        SUBMITTED: frozenset({CLOSED}),
        ESCALATED: frozenset({GATHERING}),
        CLOSED: frozenset(),
    }


@pytest.mark.parametrize(
    ("source", "target"),
    [(source, target) for source, targets in ALLOWED_TRANSITIONS.items() for target in targets],
)
def test_every_legal_transition_succeeds(service, source: str, target: str) -> None:
    request = _open(service, f"REQ-{source}-{target}")
    if source != OPEN:
        request.state = source
        service.session.flush()
    gated = target in {PARTNER_KDE_REQUESTED, SUBMITTED}
    changed_request, changed = service.transition(
        request.id,
        target,
        expected_version=request.version,
        now=NOW,
        approval=Approval("human-approver", NOW) if gated else None,
        idempotency_key="legal-transition" if gated else None,
    )
    assert changed
    assert changed_request.state == target


def test_illegal_transition_is_rejected(service) -> None:
    request = _open(service)
    with pytest.raises(IllegalTransition):
        service.transition(request.id, SUBMITTED, expected_version=request.version, now=NOW)
    assert request.state == OPEN


def test_partner_request_requires_attributable_approval(service) -> None:
    request = _move(service, _open(service), GATHERING)
    request = _move(service, request, GAPS_BLOCKING)
    with pytest.raises(ApprovalRequired):
        service.transition(
            request.id, PARTNER_KDE_REQUESTED,
            expected_version=request.version, now=NOW, idempotency_key="partner-v1",
        )
    assert request.state == GAPS_BLOCKING


def test_submit_requires_attributable_approval(service) -> None:
    request = _move(service, _open(service), GATHERING)
    request = _move(service, request, EXTRACT_READY)
    with pytest.raises(ApprovalRequired):
        service.transition(
            request.id, SUBMITTED,
            expected_version=request.version, now=NOW, idempotency_key="submit-v1",
        )
    assert request.state == EXTRACT_READY


def test_automated_identity_cannot_approve_submission(service) -> None:
    request = _move(service, _open(service), GATHERING)
    request = _move(service, request, EXTRACT_READY)
    with pytest.raises(ApprovalRequired, match="human identity"):
        service.transition(
            request.id, SUBMITTED, expected_version=request.version, now=NOW,
            approval=Approval("system", NOW), idempotency_key="submit-v1",
        )


def test_double_submit_is_idempotent_and_audited_once(service) -> None:
    request = _move(service, _open(service), GATHERING)
    request = _move(service, request, EXTRACT_READY)
    approval = Approval("food-safety-director", NOW)
    request, changed = service.transition(
        request.id, SUBMITTED, expected_version=request.version, now=NOW,
        approval=approval, idempotency_key="submit-v1",
    )
    assert changed
    _, repeated = service.transition(
        request.id, SUBMITTED, expected_version=999, now=NOW,
        approval=approval, idempotency_key="submit-v1",
    )
    assert not repeated
    events = audit_events_for(service.session, request.id)
    assert sum(event.action == "fda_extract_submitted" for event in events) == 1


def test_optimistic_concurrency_conflict(service) -> None:
    request = _open(service)
    with pytest.raises(ConcurrencyConflict):
        service.transition(request.id, GATHERING, expected_version=request.version + 1, now=NOW)
    assert request.state == OPEN


def test_database_optimistic_lock_rejects_stale_session(tmp_path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'concurrency.sqlite3'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    first_session = factory()
    first_service = TraceabilityRequestService(first_session)
    first_service.open_request("REQ-CONCURRENT", "lot-bag", NOW)
    first_session.commit()

    second_session = factory()
    second_service = TraceabilityRequestService(second_session)
    first_request = first_service.get("REQ-CONCURRENT")
    second_request = second_service.get("REQ-CONCURRENT")
    first_service.transition(
        first_request.id, GATHERING, expected_version=first_request.version, now=NOW,
    )
    first_session.commit()

    with pytest.raises(ConcurrencyConflict, match="another transaction"):
        second_service.transition(
            second_request.id, GATHERING,
            expected_version=second_request.version, now=NOW,
        )
    second_session.rollback()
    first_session.close()
    second_session.close()


def test_near_deadline_escalates_unresolved_request(service) -> None:
    request = _move(service, _open(service), GATHERING)
    request = _move(service, request, GAPS_BLOCKING)
    request, changed = service.advance(
        request.id, expected_version=request.version, now=NOW + timedelta(hours=20),
    )
    assert changed
    assert request.state == ESCALATED
    assert service.time_remaining(request, NOW + timedelta(hours=20)) == timedelta(hours=4)


def test_clock_does_not_escalate_extract_ready(service) -> None:
    request = _move(service, _open(service), GATHERING)
    request = _move(service, request, EXTRACT_READY)
    _, changed = service.advance(
        request.id, expected_version=request.version, now=NOW + timedelta(hours=23),
    )
    assert not changed
    assert request.state == EXTRACT_READY


def test_audit_rows_reject_update_and_delete(service) -> None:
    request = _open(service)
    service.session.commit()
    event = audit_events_for(service.session, request.id)[0]
    event.action = "tampered"
    with pytest.raises(RuntimeError, match="append-only"):
        service.session.flush()
    service.session.rollback()

    event = service.session.query(AuditEvent).first()
    service.session.delete(event)
    with pytest.raises(RuntimeError, match="append-only"):
        service.session.flush()
