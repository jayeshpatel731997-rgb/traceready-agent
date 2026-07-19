"""FastAPI surface over the existing governed lifecycle—no business rules."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from threading import RLock
from typing import Callable, Iterable, Sequence

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from seed.seed import ROMAINE_EXPECTED_ROUTE, load_scenario

from .agent.ai_client import MockAIClient
from .agent.drafting import draft_fda_summary, draft_kde_request
from .agent.orchestrator import TraceabilityOrchestrator
from .audit import audit_events_for
from .config import FRONTEND_DEV_ORIGINS
from .db import Base
from .lifecycle import (
    ESCALATED,
    Approval,
    ApprovalRequired,
    ConcurrencyConflict,
    IllegalTransition,
    TraceabilityRequestService,
)
from .models import TraceabilityRequest
from .rules.kde_completeness import validate_kdes
from .rules.recall_readiness import assess_recall_readiness
from .rules.traceability_graph import verify_traceability_chain
from .schemas import CTERecord, TransformationLinkRecord


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ApprovalAction(BaseModel):
    approved_by: str = Field(min_length=1)
    approved_at: datetime
    idempotency_key: str = Field(min_length=1)
    expected_version: int = Field(ge=1)


class PartnerKDEAction(ApprovalAction):
    partner: str = Field(min_length=1)


class AdvanceAction(BaseModel):
    expected_version: int = Field(ge=1)


@dataclass(frozen=True)
class RequestRecords:
    ctes: list[CTERecord]
    links: list[TransformationLinkRecord]
    expected_route: Sequence[str]


class DemoState:
    def __init__(self, now_provider: Callable[[], datetime]) -> None:
        self.now_provider = now_provider
        self.lock = RLock()
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session: Session = sessionmaker(bind=self.engine, expire_on_commit=False)()
        self.service = TraceabilityRequestService(self.session)
        self.orchestrator = TraceabilityOrchestrator(self.service, MockAIClient())
        self.records: dict[str, RequestRecords] = {}
        self._seed()

    def _seed(self) -> None:
        now = self.now_provider()
        scenarios = (
            ("REQ-READY", "ready", now - timedelta(hours=2), now - timedelta(minutes=30)),
            ("REQ-GAPS", "missing_kde", now - timedelta(hours=4), now - timedelta(hours=3)),
            ("REQ-ESCALATED", "unlinked_transformation", now - timedelta(hours=21), now - timedelta(hours=20)),
        )
        for request_id, scenario, opened_at, evaluated_at in scenarios:
            ctes, links = load_scenario(scenario)
            self.records[request_id] = RequestRecords(ctes, links, ROMAINE_EXPECTED_ROUTE)
            self.orchestrator.detect_and_evaluate(
                request_id, "lot-bag", opened_at, ctes, links,
                ROMAINE_EXPECTED_ROUTE, evaluated_at,
            )
        escalated = self.service.get("REQ-ESCALATED")
        self.service.advance(
            escalated.id, expected_version=escalated.version, now=now,
        )
        self.session.commit()


def _iso(value: datetime) -> str:
    aware = value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
    return aware.isoformat()


def _audit_payload(state: DemoState, request_id: str) -> list[dict[str, object]]:
    return [
        {
            "id": event.id,
            "occurred_at": _iso(event.occurred_at),
            "actor": event.actor,
            "action": event.action,
            "payload": event.payload,
        }
        for event in audit_events_for(state.session, request_id)
    ]


def _request_summary(state: DemoState, request: TraceabilityRequest) -> dict[str, object]:
    remaining = state.service.time_remaining(request, state.now_provider()).total_seconds()
    return {
        "id": request.id,
        "target_lot_id": request.target_lot_id,
        "state": request.state,
        "opened_at": _iso(request.opened_at),
        "deadline_at": _iso(request.deadline_at),
        "time_remaining_seconds": remaining,
        "escalated": request.state == ESCALATED,
        "version": request.version,
    }


def _detail(state: DemoState, request_id: str) -> dict[str, object]:
    request = state.service.get(request_id)
    records = state.records[request_id]
    chain = verify_traceability_chain(request.target_lot_id, records.ctes, records.links)
    readiness = assess_recall_readiness(
        request.target_lot_id, records.ctes, records.links, records.expected_route,
    )
    validations = [
        {"cte_id": cte.id, "cte_type": cte.type, **validate_kdes(cte).model_dump()}
        for cte in chain.ctes
    ]
    incomplete = [
        (cte, validate_kdes(cte)) for cte in chain.ctes if not validate_kdes(cte).complete
    ]
    partner_draft = (
        draft_kde_request("Responsible partner", incomplete[0][0], incomplete[0][1], MockAIClient()).model_dump()
        if incomplete else None
    )
    return {
        **_request_summary(state, request),
        "chain": {
            "lot_ids": chain.lot_ids,
            "ctes": [cte.model_dump(mode="json") for cte in chain.ctes],
            "transformation_links": [link.model_dump() for link in records.links],
        },
        "gaps": [gap.model_dump() for gap in readiness.blocking_gaps],
        "kde_validations": validations,
        "recall_readiness": readiness.model_dump(mode="json"),
        "drafts": {
            "partner_kde_request": partner_draft,
            "fda_summary": draft_fda_summary(
                request.target_lot_id, readiness, MockAIClient(),
            ).model_dump(),
        },
        "audit": _audit_payload(state, request_id),
    }


def _domain_error(error: Exception) -> HTTPException:
    if isinstance(error, ApprovalRequired):
        return HTTPException(status_code=403, detail=str(error))
    if isinstance(error, (IllegalTransition, ConcurrencyConflict, ValueError)):
        return HTTPException(status_code=409, detail=str(error))
    if isinstance(error, KeyError):
        return HTTPException(status_code=404, detail=str(error))
    return HTTPException(status_code=500, detail="Unexpected lifecycle error")


def create_app(now_provider: Callable[[], datetime] = utc_now) -> FastAPI:
    app = FastAPI(title="TraceReady", version="0.4.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(FRONTEND_DEV_ORIGINS),
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    state = DemoState(now_provider)
    app.state.demo = state

    @app.get("/requests")
    def list_requests() -> list[dict[str, object]]:
        with state.lock:
            requests = state.session.scalars(select(TraceabilityRequest).order_by(TraceabilityRequest.deadline_at)).all()
            return [_request_summary(state, request) for request in requests]

    @app.get("/requests/{request_id}")
    def request_detail(request_id: str) -> dict[str, object]:
        with state.lock:
            try:
                return _detail(state, request_id)
            except Exception as error:
                raise _domain_error(error) from error

    @app.post("/requests/{request_id}/request-kdes")
    def request_kdes(request_id: str, body: PartnerKDEAction) -> dict[str, object]:
        with state.lock:
            try:
                records = state.records[request_id]
                incomplete = next(
                    (cte for cte in records.ctes if not validate_kdes(cte).complete), None,
                )
                if incomplete is None:
                    raise IllegalTransition("No incomplete CTE is available for a partner KDE request")
                artifact = state.orchestrator.request_partner_kdes(
                    request_id,
                    body.partner,
                    incomplete,
                    Approval(body.approved_by, body.approved_at),
                    body.idempotency_key,
                    state.now_provider(),
                    body.expected_version,
                )
                state.session.commit()
                return {"changed": True, "request": _request_summary(state, state.service.get(request_id)), "draft": artifact.model_dump()}
            except Exception as error:
                state.session.rollback()
                raise _domain_error(error) from error

    @app.post("/requests/{request_id}/submit")
    def submit(request_id: str, body: ApprovalAction) -> dict[str, object]:
        with state.lock:
            try:
                records = state.records[request_id]
                readiness = assess_recall_readiness(
                    target_lot_id=state.service.get(request_id).target_lot_id,
                    ctes=records.ctes,
                    transformation_links=records.links,
                    expected_route=records.expected_route,
                )
                changed = state.orchestrator.submit(
                    request_id,
                    readiness,
                    Approval(body.approved_by, body.approved_at),
                    body.idempotency_key,
                    state.now_provider(),
                    body.expected_version,
                )
                state.session.commit()
                return {"changed": changed, "request": _request_summary(state, state.service.get(request_id))}
            except Exception as error:
                state.session.rollback()
                raise _domain_error(error) from error

    @app.post("/requests/{request_id}/advance")
    def advance(request_id: str, body: AdvanceAction) -> dict[str, object]:
        with state.lock:
            try:
                request, changed = state.service.advance(
                    request_id, expected_version=body.expected_version, now=state.now_provider(),
                )
                state.session.commit()
                return {"changed": changed, "request": _request_summary(state, request)}
            except Exception as error:
                state.session.rollback()
                raise _domain_error(error) from error

    @app.get("/requests/{request_id}/audit")
    def request_audit(request_id: str) -> list[dict[str, object]]:
        with state.lock:
            try:
                state.service.get(request_id)
                return _audit_payload(state, request_id)
            except Exception as error:
                raise _domain_error(error) from error

    @app.get("/kpis")
    def kpis() -> dict[str, object]:
        with state.lock:
            requests = list(state.session.scalars(select(TraceabilityRequest)))
            ready_durations: list[float] = []
            escalated_count = 0
            current_ready = 0
            gap_counts: Counter[str] = Counter()
            for request in requests:
                events = audit_events_for(state.session, request.id)
                ready_event = next(
                    (event for event in events if event.action.endswith("->extract_ready") and event.occurred_at <= request.deadline_at),
                    None,
                )
                if ready_event:
                    ready_durations.append((ready_event.occurred_at - request.opened_at).total_seconds())
                if any(event.action.endswith("->escalated") for event in events):
                    escalated_count += 1
                records = state.records[request.id]
                readiness = assess_recall_readiness(
                    request.target_lot_id, records.ctes, records.links, records.expected_route,
                )
                current_ready += int(readiness.ready)
                gap_counts.update(gap.gap_type for gap in readiness.blocking_gaps)
            total = len(requests)
            return {
                "request_count": total,
                "readiness_within_24h_rate": round(100 * len(ready_durations) / total, 1) if total else 0.0,
                "escalation_rate": round(100 * escalated_count / total, 1) if total else 0.0,
                "average_time_to_ready_seconds": round(sum(ready_durations) / len(ready_durations), 1) if ready_durations else None,
                "gaps_by_type": dict(sorted(gap_counts.items())),
                "target_lots_recall_ready_rate": round(100 * current_ready / total, 1) if total else 0.0,
            }

    return app
