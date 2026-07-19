"""Persisted domain model. Decision results remain immutable value objects."""

from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, JSON, String, UniqueConstraint, event
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base
from .schemas import KDEValidationResult, RecallReadinessResult, TraceabilityGap


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Party(Base):
    __tablename__ = "parties"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    role: Mapped[str] = mapped_column(String(32))


class Product(Base):
    __tablename__ = "products"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    ftl_category: Mapped[str] = mapped_column(String(100))
    in_scope: Mapped[bool] = mapped_column(Boolean, default=True)


class TraceabilityLot(Base):
    __tablename__ = "traceability_lots"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tlc: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    source_party_id: Mapped[str] = mapped_column(ForeignKey("parties.id"))
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    source_party: Mapped[Party] = relationship()
    product: Mapped[Product] = relationship()

    __mapper_args__ = {"version_id_col": version}


class CTE(Base):
    __tablename__ = "ctes"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    type: Mapped[str] = mapped_column(String(32), index=True)
    party_id: Mapped[str] = mapped_column(ForeignKey("parties.id"))
    lot_id: Mapped[str] = mapped_column(ForeignKey("traceability_lots.id"), index=True)
    event_date: Mapped[date] = mapped_column(Date)
    ship_from: Mapped[str | None] = mapped_column(String(200))
    ship_to: Mapped[str | None] = mapped_column(String(200))
    shipment_link_id: Mapped[str | None] = mapped_column(String(100), index=True)
    reference_doc_type: Mapped[str | None] = mapped_column(String(50))
    reference_doc_number: Mapped[str | None] = mapped_column(String(100))
    kde_payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    idempotency_scope: Mapped[str | None] = mapped_column(String(100))
    idempotency_key: Mapped[str | None] = mapped_column(String(100))
    approval_state: Mapped[str] = mapped_column(String(32), default="not_required")

    __table_args__ = (UniqueConstraint("idempotency_scope", "idempotency_key"),)
    __mapper_args__ = {"version_id_col": version}


class TransformationLink(Base):
    __tablename__ = "transformation_links"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    output_lot_id: Mapped[str] = mapped_column(ForeignKey("traceability_lots.id"), index=True)
    input_lot_id: Mapped[str] = mapped_column(ForeignKey("traceability_lots.id"), index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __table_args__ = (UniqueConstraint("output_lot_id", "input_lot_id"),)
    __mapper_args__ = {"version_id_col": version}


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    actor: Mapped[str] = mapped_column(String(100))
    action: Mapped[str] = mapped_column(String(100))
    entity_type: Mapped[str] = mapped_column(String(100))
    entity_id: Mapped[str] = mapped_column(String(100))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    idempotency_scope: Mapped[str | None] = mapped_column(String(100))
    request_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TraceabilityRequest(Base):
    __tablename__ = "traceability_requests"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    target_lot_id: Mapped[str] = mapped_column(String(64), index=True)
    state: Mapped[str] = mapped_column(String(32), default="open", index=True)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    deadline_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}


class IdempotencyRecord(Base):
    __tablename__ = "idempotency_records"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    request_id: Mapped[str] = mapped_column(ForeignKey("traceability_requests.id"), index=True)
    action: Mapped[str] = mapped_column(String(64))
    idempotency_key: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    __table_args__ = (UniqueConstraint("request_id", "action", "idempotency_key"),)


def _reject_audit_mutation(_mapper: object, _connection: object, _target: AuditEvent) -> None:
    raise RuntimeError("AuditEvent rows are append-only")


event.listen(AuditEvent, "before_update", _reject_audit_mutation)
event.listen(AuditEvent, "before_delete", _reject_audit_mutation)


__all__ = [
    "Party", "Product", "TraceabilityLot", "CTE", "TransformationLink",
    "KDEValidationResult", "TraceabilityGap", "RecallReadinessResult", "AuditEvent",
    "TraceabilityRequest", "IdempotencyRecord",
]
