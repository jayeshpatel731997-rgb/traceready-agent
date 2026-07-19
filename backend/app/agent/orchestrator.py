"""One bounded Phase 2 orchestrator: extraction then deterministic handoff."""

from dataclasses import dataclass

from ..rules.kde_completeness import validate_kdes
from ..schemas import CTERecord, ExtractedCTE, KDEValidationResult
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
