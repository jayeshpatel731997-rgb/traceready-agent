import pytest

from backend.app.agent.ai_client import AIClient, MockAIClient
from backend.app.agent.drafting import draft_fda_summary, draft_kde_request
from backend.app.rules.kde_completeness import validate_kdes
from backend.app.rules.recall_readiness import assess_recall_readiness
from backend.app.schemas import CTERecord
from seed.seed import ROMAINE_EXPECTED_ROUTE, load_scenario


def test_kde_request_uses_exact_deterministic_gaps_once() -> None:
    ctes, _ = load_scenario("missing_kde")
    cte = next(item for item in ctes if item.id == "receive-distributor")
    validation = validate_kdes(cte)
    request = draft_kde_request("Distributor QA", cte, validation, MockAIClient())
    assert request.status == "draft"
    assert request.missing_kdes == validation.missing == ["tlc_source"]
    assert request.invalid_kdes == validation.invalid
    assert request.narrative_body.count("tlc_source") == 1


def test_fda_summary_fields_are_reconstructed_from_readiness() -> None:
    ctes, links = load_scenario("ready")
    readiness = assess_recall_readiness("lot-bag", ctes, links, ROMAINE_EXPECTED_ROUTE)
    summary = draft_fda_summary("lot-bag", readiness, MockAIClient())
    assert summary.status == "draft"
    assert summary.target_lot == "lot-bag"
    assert summary.ready is readiness.ready
    assert summary.extract_row_count == len(readiness.extract_rows)
    assert summary.blocking_gaps == []
    assert summary.narrative_body


def test_blocked_fda_summary_lists_each_deterministic_gap_once() -> None:
    ctes, links = load_scenario("missing_kde")
    readiness = assess_recall_readiness("lot-bag", ctes, links, ROMAINE_EXPECTED_ROUTE)
    summary = draft_fda_summary("lot-bag", readiness, MockAIClient())
    assert not summary.ready
    assert summary.blocking_gaps == [gap.detail for gap in readiness.blocking_gaps]
    for gap in summary.blocking_gaps:
        assert summary.narrative_body.count(gap) == 1


class BadNarrativeClient(AIClient):
    def extract(self, document, declared_cte_type, schema):
        raise NotImplementedError

    def narrative(self, purpose, facts):
        if purpose == "kde_request":
            gap = facts["missing_kdes"][0]
            return f"Missing {gap}; repeated {gap}."
        return "facts omitted"


class WrongDecisionClient(AIClient):
    def extract(self, document, declared_cte_type, schema):
        raise NotImplementedError

    def narrative(self, purpose, facts):
        return f"Draft summary for {facts['target_lot']}: not ready; extract contains {facts['extract_row_count']} rows."


def test_kde_request_rejects_duplicate_gap_mentions() -> None:
    ctes, _ = load_scenario("missing_kde")
    cte = next(item for item in ctes if item.id == "receive-distributor")
    with pytest.raises(ValueError, match="exactly once"):
        draft_kde_request("Distributor QA", cte, validate_kdes(cte), BadNarrativeClient())


def test_fda_summary_rejects_changed_or_omitted_facts() -> None:
    ctes, links = load_scenario("ready")
    readiness = assess_recall_readiness("lot-bag", ctes, links, ROMAINE_EXPECTED_ROUTE)
    with pytest.raises(ValueError, match="target lot"):
        draft_fda_summary("lot-bag", readiness, BadNarrativeClient())
    with pytest.raises(ValueError, match="ready decision"):
        draft_fda_summary("lot-bag", readiness, WrongDecisionClient())
