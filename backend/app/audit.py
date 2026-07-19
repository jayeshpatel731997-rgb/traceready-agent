"""Append-only audit creation helper; no update/delete API is exposed."""

from sqlalchemy.orm import Session

from .models import AuditEvent


def append_audit_event(session: Session, **values: object) -> AuditEvent:
    event = AuditEvent(**values)
    session.add(event)
    session.flush()
    return event
