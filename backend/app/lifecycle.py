"""Deterministic, approval-gated traceability-request state machine."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from .audit import append_audit_event
from .config import FDA_REQUEST_RESPONSE_HOURS, NEAR_DEADLINE_HOURS
from .models import IdempotencyRecord, TraceabilityRequest

OPEN = "open"
GATHERING = "gathering"
GAPS_BLOCKING = "gaps_blocking"
PARTNER_KDE_REQUESTED = "partner_kde_requested"
EXTRACT_READY = "extract_ready"
SUBMITTED = "submitted"
ESCALATED = "escalated"
CLOSED = "closed"

ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    OPEN: frozenset({GATHERING, ESCALATED}),
    GATHERING: frozenset({GAPS_BLOCKING, EXTRACT_READY, ESCALATED}),
    GAPS_BLOCKING: frozenset({PARTNER_KDE_REQUESTED, ESCALATED}),
    PARTNER_KDE_REQUESTED: frozenset({GATHERING, ESCALATED}),
    EXTRACT_READY: frozenset({SUBMITTED, CLOSED}),
    SUBMITTED: frozenset({CLOSED}),
    ESCALATED: frozenset({GATHERING}),
    CLOSED: frozenset(),
}

APPROVAL_GATED_STATES = frozenset({PARTNER_KDE_REQUESTED, SUBMITTED})
UNRESOLVED_STATES = frozenset({OPEN, GATHERING, GAPS_BLOCKING, PARTNER_KDE_REQUESTED})
RESERVED_AUTOMATED_APPROVERS = frozenset({"system", "agent", "ai", "automation"})


class IllegalTransition(ValueError):
    pass


class ApprovalRequired(PermissionError):
    pass


class ConcurrencyConflict(RuntimeError):
    pass


@dataclass(frozen=True)
class Approval:
    approved_by: str
    approved_at: datetime

    def validate(self, now: datetime) -> None:
        if not self.approved_by.strip():
            raise ApprovalRequired("Approval requires an attributable approved_by")
        if self.approved_by.strip().lower() in RESERVED_AUTOMATED_APPROVERS:
            raise ApprovalRequired("Approval must be attributable to a human identity")
        if _aware(self.approved_at) > _aware(now):
            raise ApprovalRequired("Approval time cannot be in the future")


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


class TraceabilityRequestService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def open_request(self, request_id: str, target_lot_id: str, opened_at: datetime) -> TraceabilityRequest:
        opened_at = _aware(opened_at)
        request = TraceabilityRequest(
            id=request_id,
            target_lot_id=target_lot_id,
            state=OPEN,
            opened_at=opened_at,
            deadline_at=opened_at + timedelta(hours=FDA_REQUEST_RESPONSE_HOURS),
            updated_at=opened_at,
        )
        self.session.add(request)
        self.session.flush()
        self._audit(request, "request_opened", opened_at, {"target_lot_id": target_lot_id})
        return request

    def get(self, request_id: str) -> TraceabilityRequest:
        request = self.session.get(TraceabilityRequest, request_id)
        if request is None:
            raise KeyError(f"Unknown traceability request: {request_id}")
        return request

    def time_remaining(self, request: TraceabilityRequest, now: datetime) -> timedelta:
        return _aware(request.deadline_at) - _aware(now)

    def transition(
        self,
        request_id: str,
        target_state: str,
        *,
        expected_version: int,
        now: datetime,
        approval: Approval | None = None,
        idempotency_key: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> tuple[TraceabilityRequest, bool]:
        request = self.get(request_id)
        action = f"transition_to_{target_state}"
        if idempotency_key and self._already_processed(request_id, action, idempotency_key):
            return request, False
        if request.version != expected_version:
            raise ConcurrencyConflict(
                f"Expected version {expected_version}; current version is {request.version}"
            )
        if target_state not in ALLOWED_TRANSITIONS.get(request.state, frozenset()):
            raise IllegalTransition(f"Illegal transition: {request.state} -> {target_state}")
        now = _aware(now)
        if target_state in APPROVAL_GATED_STATES:
            if not idempotency_key:
                raise ValueError(f"Transition to {target_state} requires an idempotency key")
            if approval is None:
                raise ApprovalRequired(f"Transition to {target_state} requires human approval")
            approval.validate(now)
            if _aware(approval.approved_at) < _aware(request.opened_at):
                raise ApprovalRequired("Approval cannot predate the traceability request")
            self._audit(request, "approval_recorded", now, {
                "approved_by": approval.approved_by,
                "approved_at": _aware(approval.approved_at).isoformat(),
                "approved_action": target_state,
            }, actor=approval.approved_by)
        if idempotency_key:
            self.session.add(IdempotencyRecord(
                request_id=request_id, action=action, idempotency_key=idempotency_key, created_at=now,
            ))
        previous = request.state
        request.state = target_state
        request.updated_at = now
        try:
            self.session.flush()
        except StaleDataError as error:
            raise ConcurrencyConflict("Request changed in another transaction") from error
        payload = dict(metadata or {})
        payload.update({"from_state": previous, "to_state": target_state})
        if approval:
            payload.update({
                "approved_by": approval.approved_by,
                "approved_at": _aware(approval.approved_at).isoformat(),
            })
        actor = approval.approved_by if approval else "system"
        self._audit(request, f"transition:{previous}->{target_state}", now, payload, actor=actor)
        if target_state == PARTNER_KDE_REQUESTED:
            self._audit(request, "partner_kde_request_sent", now, payload, actor=actor)
        elif target_state == SUBMITTED:
            self._audit(request, "fda_extract_submitted", now, payload, actor=actor)
        return request, True

    def advance(self, request_id: str, *, expected_version: int, now: datetime) -> tuple[TraceabilityRequest, bool]:
        request = self.get(request_id)
        if request.state not in UNRESOLVED_STATES:
            return request, False
        if self.time_remaining(request, now) > timedelta(hours=NEAR_DEADLINE_HOURS):
            return request, False
        return self.transition(
            request_id,
            ESCALATED,
            expected_version=expected_version,
            now=now,
            metadata={"time_remaining_seconds": self.time_remaining(request, now).total_seconds()},
        )

    def _already_processed(self, request_id: str, action: str, key: str) -> bool:
        return self.session.scalar(select(IdempotencyRecord.id).where(
            IdempotencyRecord.request_id == request_id,
            IdempotencyRecord.action == action,
            IdempotencyRecord.idempotency_key == key,
        )) is not None

    def _audit(
        self,
        request: TraceabilityRequest,
        action: str,
        now: datetime,
        payload: dict[str, Any],
        *,
        actor: str = "system",
    ) -> None:
        append_audit_event(
            self.session,
            occurred_at=_aware(now),
            actor=actor,
            action=action,
            entity_type="traceability_request",
            entity_id=request.id,
            payload=payload,
            request_started_at=request.opened_at,
            deadline_at=request.deadline_at,
        )
