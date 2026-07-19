# Decisions

- **24-hour window:** `FDA_REQUEST_RESPONSE_HOURS` reflects 21 CFR 1.1455 and the FDA rule overview.
- **Date caveat:** `COMPLIANCE_DATE` retains the requested `2028-07-20` forcing-function value. FDA currently describes January 20, 2026 as the original compliance date and says Congress directed it not to enforce before July 20, 2028. This prototype is not legal advice.
- **CTE/KDE profiles:** Requirements are CTE- and circumstance-specific under 21 CFR 1.1325–1.1350. The baseline and romaine profiles are explicit prototype interpretations; harvesting/cooling fields are scenario requirements, not claimed universal mappings.
- **TLC validation:** FDA does not prescribe a universal format. The regex is a conservative structural proxy: 3–50 uppercase letters, digits, dots, underscores, or hyphens.
- **Graph implementation:** Plain Python is sufficient for a small deterministic traversal; no graph dependency is justified.
- **Link definition:** Shipping/receiving links require an explicit correlation key plus matching TLC, endpoints, and chronology. Transformations require explicit output/input lot rows.
- **Accuracy:** Labeled-fixture accuracy is a synthetic regression measure, not evidence of production or regulatory accuracy.
- **AI boundary:** Structured AI locates raw document values and drafts prose. Confidence gates withhold absent/uncertain candidates; deterministic code canonicalizes accepted identifiers/dates before unchanged completeness, matching, continuity, and readiness rules run.
- **Identifier normalization:** NFKC, trim, uppercase, and known separator runs (whitespace, dot, underscore, slash) → one hyphen. Arbitrary punctuation is preserved. This conservatively reconciles formatting variants while limiting false matches; over-normalization remains a documented risk.
- **No semantic aliases:** Values such as `PROC-B` and `PROCESSOR-B` remain different. Any future facility alias must come from governed master data, not AI or character normalization.
- **Date normalization:** ISO `YYYY-MM-DD`, dotted `YYYY.MM.DD`, and explicitly assumed U.S. `MM/DD/YYYY` are accepted. Other formats are withheld as gaps rather than guessed.
- **Mock-first execution:** `MockAIClient` is the no-key default and is explicitly used by tests/demo. The dormant real adapter uses Responses API Pydantic structured outputs with `gpt-5.6-sol`, verified against current OpenAI documentation on 2026-07-19.
- **No sending:** KDE requests and FDA summaries are typed `draft` artifacts only. Phase 2 has no approval, state machine, sending, submission, or 24-hour-clock workflow.
- **Approval gates:** Partner KDE communication and FDA submission require a non-automated `approved_by`, an `approved_at` within the request lifetime, an idempotency key, and append-only audit attribution.
- **Near-deadline horizon:** Four hours remaining triggers deterministic escalation for unresolved requests. This is a prototype workflow assumption, not an FDA requirement.
- **Escalation recovery:** `escalated → gathering` is allowed because `closed` is the only terminal state; this lets human-led remediation resume after escalation.
- **Audit immutability:** The application exposes append-only creation/read helpers and ORM mutation guards reject update/delete. Database-level privileges/triggers belong to a later deployment hardening phase.
- **API authority:** FastAPI delegates every transition and consequential action to the Phase 3 service; there is no generic transition route and no API-only submission implementation.
- **Presentation ordering:** CTEs that share a date use a documented display precedence so the chain is readable. This ordering affects presentation only and never creates or validates an edge.
- **Phase 4 KPI:** The headline rate is seeded requests that reached `extract_ready` within 24 hours divided by all seeded requests. The 33.3% demo value is synthetic portfolio data, not operational or regulatory evidence.

Primary references:

- https://www.ecfr.gov/current/title-21/chapter-I/subchapter-A/part-1/subpart-S
- https://www.fda.gov/food/food-safety-modernization-act-fsma/fsma-final-rule-requirements-additional-traceability-records-certain-foods
- https://developers.openai.com/api/docs/guides/structured-outputs
