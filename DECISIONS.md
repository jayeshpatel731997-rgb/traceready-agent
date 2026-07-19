# TraceReady decisions and assumptions

This document separates regulatory references from synthetic prototype assumptions. Nothing here is legal advice.

## Regulatory framing

- **24-hour response window:** The prototype uses `FDA_REQUEST_RESPONSE_HOURS = 24`, based on 21 CFR 1.1455 and the FDA Food Traceability Rule overview.
- **CTEs and KDEs:** CTE/KDE obligations vary by event and circumstance under 21 CFR 1.1325–1.1350. The explicit mappings in `config.py` are scoped prototype profiles and require qualified confirmation before real use.
- **Date nuance:** January 20, 2026 was the rule's original compliance date. `COMPLIANCE_DATE = "2028-07-20"` records the current forcing-function date because FDA says Congress directed the agency not to enforce the rule before July 20, 2028. This distinction is retained rather than presenting the latter as a rewritten universal compliance date.
- **FTL categories:** The committed category tuple is illustrative, not an exhaustive or legal classification system. Product scope is seeded rather than inferred by AI.

Primary sources:

- [21 CFR Part 1, Subpart S](https://www.ecfr.gov/current/title-21/chapter-I/subchapter-A/part-1/subpart-S)
- [FDA Food Traceability Rule overview](https://www.fda.gov/food/food-safety-modernization-act-fsma/fsma-final-rule-requirements-additional-traceability-records-certain-foods)

## Deterministic rule assumptions

- **Required KDE profiles — synthetic assumption, confirm:** The baseline/romaine mappings demonstrate CTE-specific validation. Harvesting and cooling fields are scenario requirements, not claimed universal mappings.
- **Expected route — synthetic assumption, confirm:** Recall readiness validates the configured romaine route, not the presence of all seven CTE types for every food chain.
- **TLC format proxy — synthetic assumption, confirm:** FDA does not prescribe one universal TLC regex. The prototype accepts 3–50 uppercase letters, digits, dots, underscores, or hyphens after normalization.
- **Identifier normalization — synthetic assumption, confirm:** NFKC, trim, uppercase, and runs of whitespace/dot/underscore/slash become one hyphen. Other punctuation is preserved to reduce accidental collisions.
- **No semantic alias inference:** `PROC-B` and `PROCESSOR-B` remain distinct. Facility identity equivalence belongs in governed master data with provenance and review, never in AI or character normalization.
- **Date normalization — synthetic assumption, confirm:** ISO `YYYY-MM-DD`, dotted `YYYY.MM.DD`, and explicitly assumed U.S. `MM/DD/YYYY` are accepted. Ambiguous formats are withheld rather than guessed.
- **Unbroken shipment link — synthetic assumption, confirm:** Shipping and receiving require an explicit shared correlation key, matching TLC/endpoints, and chronology. Field proximity or fuzzy similarity never creates an edge.
- **Transformation link:** Output-to-input lot relationships must be explicit. Missing inputs produce `unlinked_transformation` and block traceback.
- **Plain-Python graph:** The demonstration graph is small; a graph dependency would add weight without clarifying traversal.
- **Synthetic accuracy:** Labeled-fixture accuracy is a regression metric, not evidence of regulatory, legal, or production performance.

## AI boundary

- Structured AI may locate raw candidate KDE values and draft prose only.
- Confidence below `MIN_EXTRACTION_CONFIDENCE = 0.80` withholds the candidate so deterministic validation sees a gap. Confidence cannot make a record complete.
- Deterministic code performs every canonicalization that can affect matching.
- `MockAIClient` is the no-key default for tests, demo, UI seed data, screenshots, and compose.
- The dormant real adapter is optional behind a developer-supplied local `OPENAI_API_KEY`; credentials are never created, requested, or committed.

## Governance assumptions

- **Four-hour horizon — synthetic assumption, confirm:** `NEAR_DEADLINE_HOURS = 4` triggers escalation for unresolved requests. It is an operational prototype threshold, not an FDA rule.
- **Gated actions:** Partner KDE communication and FDA submission require a named non-automated approver, a valid timestamp, an idempotency key, and the current record version.
- **Reserved approvers:** `system`, `agent`, `ai`, and `automation` cannot self-approve consequential actions.
- **Escalation recovery — synthetic assumption, confirm:** `escalated → gathering` permits human-led remediation; only `closed` is terminal.
- **Idempotency scope:** Keys are scoped to request and action so exact retries do not duplicate effects or audit entries.
- **Optimistic concurrency:** Integer versions reject stale state-changing requests. This is a demonstration seam, not a substitute for production authorization or transaction design.
- **Audit immutability:** ORM/application guards expose append-only create/read behavior and reject update/delete. Production enforcement also requires database permissions or triggers, retention controls, backups, and operational governance.

## Packaging and presentation

- **KPI definition — synthetic assumption, confirm:** The headline rate is requests reaching `extract_ready` within 24 hours divided by requests in the evaluated set. The seeded UI's 33.3% is intentionally illustrative.
- **Display order:** Same-date CTEs use a presentation precedence for readability. It neither creates nor validates graph edges.
- **Container validation:** The target Windows host has no Docker. GitHub Actions runs `docker compose build`; local Docker execution is documented but not claimed as tested on this host.
