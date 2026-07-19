# Architecture

Phase 1 is a deterministic Python core: typed SQLAlchemy domain records feed pure KDE validation, explicit graph traversal, and recall-readiness assembly. Stable outputs make every decision reproducible.

AI is excluded from completeness, continuity, and readiness decisions. Later phases may use structured AI only to extract candidate KDEs and draft text. Consequential actions will require approval and append-only audit.

## Phase 2 data flow

Partner text → raw per-CTE Pydantic extraction → confidence gate → deterministic identifier/date normalization → canonical `CTERecord` → unchanged deterministic validation/graph/readiness → narrative-only draft. The model never canonicalizes a value that can affect linkage.

## Phase 3 governance

A persisted, versioned `TraceabilityRequest` advances only through an explicit transition map. Deterministic readiness selects `gaps_blocking` or `extract_ready`; the four-hour horizon selects escalation. Partner requests and FDA submission require caller-supplied human approvals and scoped idempotency records. Every approval, transition, escalation, and external-action simulation appends an immutable audit event.

## Phase 4 application surface

FastAPI provides request, detail, KPI, audit, partner-request, submission, and deterministic-advance endpoints over the Phase 3 services. It deliberately exposes no generic state-transition endpoint. The React workspace consumes those routes with relative URLs and presents the countdown, chain, gaps, extract, drafts, approvals, and audit trail. Submission still reaches the existing service choke point and requires an attributable non-automated approver, timestamp, idempotency key, and optimistic-concurrency version.
