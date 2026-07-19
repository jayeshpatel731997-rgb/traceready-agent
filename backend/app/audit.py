"""Append-only audit creation helper; no update/delete API is exposed."""

from sqlalchemy.orm import Session

from .models import AuditEvent


def append_audit_event(session: Session, **values: object) -> AuditEvent:
    event = AuditEvent(**values)
    session.add(event)
    session.flush()
    return event


def audit_events_for(session: Session, request_id: str) -> list[AuditEvent]:
    from sqlalchemy import select

    return list(session.scalars(
        select(AuditEvent)
        .where(AuditEvent.entity_type == "traceability_request", AuditEvent.entity_id == request_id)
        .order_by(AuditEvent.id)
    ))
