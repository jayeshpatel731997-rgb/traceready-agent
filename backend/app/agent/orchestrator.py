"""One bounded Phase 2 orchestrator: extraction then deterministic handoff."""

from dataclasses import dataclass
from datetime import datetime
from typing import Iterable, Sequence

from ..rules.kde_completeness import validate_kdes
from ..rules.recall_readiness import assess_recall_readiness
from ..schemas import (
    CTERecord, ExtractedCTE, KDERequest, KDEValidationResult,
    RecallReadinessResult, TransformationLinkRecord,
)
from ..lifecycle import (
    CLOSED, EXTRACT_READY, GAPS_BLOCKING, GATHERING, PARTNER_KDE_REQUESTED,
    SUBMITTED, Approval, TraceabilityRequestService,
)
from .drafting import draft_kde_request
from .ai_client import AIClient
from .extraction import extract_cte, to_cte_record


@dataclass(frozen=True)
class DocumentOutcome:
    extraction: ExtractedCTE
    cte: CTERecord
    validation: KDEValidationResult


def process_document(
    document: str,
    declared_cte_type: str,
    cte_id: str,
    client: AIClient | None = None,
) -> DocumentOutcome:
    extraction = extract_cte(document, declared_cte_type, client)
    cte = to_cte_record(extraction, cte_id)
    validation = validate_kdes(cte)
    return DocumentOutcome(extraction=extraction, cte=cte, validation=validation)


class TraceabilityOrchestrator:
    """Single bounded coordinator; all decisions delegate to deterministic rules."""

    def __init__(self, service: TraceabilityRequestService, ai_client: AIClient | None = None) -> None:
        self.service = service
        self.ai_client = ai_client

    def detect_and_evaluate(
        self,
        request_id: str,
        target_lot_id: str,
        opened_at: datetime,
        ctes: Iterable[CTERecord],
        links: Iterable[TransformationLinkRecord],
        expected_route: Sequence[str],
        now: datetime,
    ) -> RecallReadinessResult:
        request = self.service.open_request(request_id, target_lot_id, opened_at)
        request, _ = self.service.transition(
            request_id, GATHERING, expected_version=request.version, now=now,
        )
        return self._evaluate(request_id, ctes, links, expected_route, now)

    def request_partner_kdes(
        self,
        request_id: str,
        partner: str,
        cte: CTERecord,
        approval: Approval,
        idempotency_key: str,
        now: datetime,
        expected_version: int | None = None,
    ) -> KDERequest:
        validation = validate_kdes(cte)
        artifact = draft_kde_request(partner, cte, validation, self.ai_client)
        request = self.service.get(request_id)
        self.service.transition(
            request_id,
            PARTNER_KDE_REQUESTED,
            expected_version=request.version if expected_version is None else expected_version,
            now=now,
            approval=approval,
            idempotency_key=idempotency_key,
            metadata={"draft": artifact.model_dump(mode="json")},
        )
        return artifact

    def revalidate_after_partner_update(
        self,
        request_id: str,
        ctes: Iterable[CTERecord],
        links: Iterable[TransformationLinkRecord],
        expected_route: Sequence[str],
        now: datetime,
    ) -> RecallReadinessResult:
        request = self.service.get(request_id)
        request, _ = self.service.transition(
            request_id, GATHERING, expected_version=request.version, now=now,
            metadata={"reason": "partner_kdes_received"},
        )
        return self._evaluate(request_id, ctes, links, expected_route, now)

    def submit(
        self,
        request_id: str,
        readiness: RecallReadinessResult,
        approval: Approval,
        idempotency_key: str,
        now: datetime,
        expected_version: int | None = None,
    ) -> bool:
        if not readiness.ready:
            raise ValueError("Cannot submit an extract that deterministic readiness has blocked")
        request = self.service.get(request_id)
        _, changed = self.service.transition(
            request_id, SUBMITTED,
            expected_version=request.version if expected_version is None else expected_version,
            now=now,
            approval=approval, idempotency_key=idempotency_key,
            metadata={"extract_row_count": len(readiness.extract_rows)},
        )
        return changed

    def close(self, request_id: str, now: datetime) -> None:
        request = self.service.get(request_id)
        self.service.transition(request_id, CLOSED, expected_version=request.version, now=now)

    def _evaluate(
        self,
        request_id: str,
        ctes: Iterable[CTERecord],
        links: Iterable[TransformationLinkRecord],
        expected_route: Sequence[str],
        now: datetime,
    ) -> RecallReadinessResult:
        request = self.service.get(request_id)
        readiness = assess_recall_readiness(
            request.target_lot_id, ctes, links, expected_route,
        )
        target = EXTRACT_READY if readiness.ready else GAPS_BLOCKING
        self.service.transition(
            request_id, target, expected_version=request.version, now=now,
            metadata={"blocking_gaps": [gap.model_dump() for gap in readiness.blocking_gaps]},
        )
        return readiness
