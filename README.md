> **SYNTHETIC, NON-COMMERCIAL PORTFOLIO PROTOTYPE — no customers, users, or revenue; not a product or service; not operated as a business.**

# TraceReady

## Problem

Assemble multi-party food-traceability records within the 24-hour FDA response window, where transformation is a common chain break.

## The gap

Gather and verify an unbroken lot chain under the clock across inconsistent partner records.

## Architecture

Deterministic KDE and chain rules; structured AI only for later extraction/drafting; approval gates; append-only audit.

## How to run

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r backend\requirements.txt
.\.venv\Scripts\python -m pytest
.\.venv\Scripts\python -m seed.seed
.\.venv\Scripts\python -m uvicorn backend.app.main:app --reload
```

GNU Make is not installed on the target host; equivalent Make targets are retained for CI/developer convenience.

Phase 2 uses `MockAIClient` automatically when `OPENAI_API_KEY` is absent. The committed tests and headless demo explicitly use the mock and make no network calls. A dormant OpenAI Responses API adapter can be enabled later by a developer-provided local environment key; credentials must never be committed.

The headless demo now also runs the Phase 3 governed request lifecycle: ready submission, missing-KDE partner remediation, and near-deadline escalation. No API or UI is included.

## KPIs

Recall-readiness rate, blocking gaps, chain continuity, validation accuracy, and time remaining in the 24-hour window.

## Screenshots

Reserved for the Phase 4 UI.

## Five interview talking points

1. Deterministic regulatory decisions, with AI restricted to extraction and drafting.
2. Explicit one-up/one-down shipment linkage instead of fuzzy inference.
3. Transformation output lots retain links to every input lot.
4. Stable, sortable recall extracts and reproducible gap results.
5. Governance seams for approval, idempotency, concurrency, escalation, and audit.
