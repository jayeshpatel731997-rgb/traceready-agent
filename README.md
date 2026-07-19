⚠️ Synthetic, non-commercial portfolio prototype. Personal academic skill-development project. Runs entirely on synthetic, locally-generated data. No customers, no users, no revenue; not offered as a product or service; not operated as a business.

# TraceReady

TraceReady is a governed FSMA Section 204 food-traceability prototype for assembling a recall record set under a 24-hour clock. It is not legal advice and is not a production FDA-submission system.

## Problem

The FDA Food Traceability Rule requires covered entities handling foods on the Food Traceability List to provide requested records in an electronic sortable spreadsheet within 24 hours. In practice, KDEs arrive from multiple partners in mismatched formats, and transformations create new lot codes that must remain explicitly linked to their inputs. When that link breaks, a contaminated lot cannot be traced reliably backward to its source or forward to its recipients.

Regulatory references: [FDA Food Traceability Rule overview](https://www.fda.gov/food/food-safety-modernization-act-fsma/fsma-final-rule-requirements-additional-traceability-records-certain-foods) and [21 CFR Part 1, Subpart S](https://www.ecfr.gov/current/title-21/chapter-I/subchapter-A/part-1/subpart-S).

## The wedge

TraceReady assembles and deterministically normalizes synthetic partner records, verifies an explicit lot chain backward and forward through transformations, identifies blocking KDE and linkage gaps, and drives a traceability request toward a sortable extract against the 24-hour clock. A named human must approve partner KDE requests and certification of an FDA extract.

## Architecture

Every consequential decision is deterministic: identifier normalization, KDE completeness, shipment matching, chain continuity, recall readiness, deadline escalation, and lifecycle transitions. Structured AI is restricted to locating raw candidate fields in messy documents and drafting text. The clone-and-run default is `MockAIClient`; no key or network model call is needed.

```mermaid
flowchart LR
    D[Partner documents] --> A[Structured extraction\nMock by default]
    A --> G[Confidence gate]
    G --> N[Deterministic normalization]
    N --> K[KDE validation]
    K --> M[Explicit record matching]
    M --> T[Traceback + traceforward graph]
    T --> R[Recall readiness]
    R --> C[24-hour lifecycle + escalation]
    C --> P{Human approval}
    P -->|approved| X[Partner request or FDA extract]
    C --> U[Append-only audit]
    A -. AI may draft text only .-> X
```

The model cannot declare a KDE complete, create a record link, decide readiness, escalate a request, approve an action, or submit an extract. Consequential actions also carry scoped idempotency keys, optimistic-concurrency versions, attributable approvals, and append-only audit events. See [ARCHITECTURE.md](ARCHITECTURE.md) and [DECISIONS.md](DECISIONS.md).

## How to run

### Primary local path: Windows PowerShell, no key

Python 3.11 and Node.js are required. From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r backend\requirements.txt
.\.venv\Scripts\python -m uvicorn backend.app.main:app --reload
```

In another terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open <http://127.0.0.1:5173>. The Vite server proxies API calls to <http://127.0.0.1:8000>. `OPENAI_API_KEY` is neither required nor requested.

Run the offline lifecycle demo and tests:

```powershell
.\.venv\Scripts\python -m seed.seed
.\.venv\Scripts\python -m pytest
cd frontend
npm test
npm run build
```

The demo prints normalized partner records, lifecycle traces, approval/audit evidence, and a `kpi_summary` without a key.

### Containerized path

```powershell
docker compose up --build
```

Then open <http://127.0.0.1:5173>. The compose stack explicitly runs without `OPENAI_API_KEY`. This host has no Docker, so image builds are validated by the GitHub Actions `containers` job rather than claimed as locally executed.

GNU Make is not installed on the target host; the Makefile remains a convenience for environments that provide it. The direct commands above are the verified path.

## KPIs

1. **24-hour readiness rate:** percentage of traceability requests fully traceable and submittable within the FDA response window.
2. Current target-lot recall-readiness rate.
3. Average time to reach extract-ready.
4. Escalation rate near the deadline.
5. Blocking gaps by deterministic type.

The seeded UI intentionally shows a synthetic **33.3%** 24-hour readiness rate: one of three active demonstration requests is extract-ready. This is portfolio test data, not evidence of legal or operational performance.

## Screenshots

### 24-hour readiness KPI

![KPI panel led by 24-hour readiness](docs/screenshots/24h-readiness-kpi.png)

### Request queue and countdown

![Recall request queue with the 24-hour countdown](docs/screenshots/request-queue-countdown.png)

### Traceability chain and break point

![Lot chain with the affected receiving event highlighted](docs/screenshots/traceability-chain-break.png)

### FDA submission approval gate

![Named-human approval gate for FDA extract submission](docs/screenshots/fda-submission-approval.png)

### Escalated request

![Escalated request nearing its deadline](docs/screenshots/escalated-request.png)

All screenshots show synthetic, locally generated records.

## Five interview talking points

1. **Deterministic linkage:** normalization reconciles formatting variants such as `raw-900` and `RAW 900`, but deliberately refuses to merge semantic aliases such as `PROC-B` and `PROCESSOR-B`; that requires governed facility master data.
2. **Hard AI boundary:** AI extracts candidate text and drafts prose only. Confidence never becomes completeness, and record matching never depends on a model.
3. **The real recall failure:** bidirectional graph traversal follows one-up/one-down shipment edges and explicit transformation input/output links, exposing orphan receipts and broken traceback.
4. **Governed 24-hour lifecycle:** partner communication and FDA certification require attributable human approval; reserved automated approvers are rejected, retries are idempotent, versions prevent stale writes, and events append to the audit trail.
5. **Review-driven build:** phased checkpoints caught AI-side canonicalization as a boundary defect; moving it into deterministic code made linkage reproducible and auditable before the API and UI were added.

## Scope and limitations

All parties, documents, CTEs, lots, approvals, and KPI values are synthetic. KDE profiles and format rules are prototype interpretations that require qualified regulatory review before any real use. Application-level audit guards demonstrate intent; production immutability would also require database privileges or triggers and operational controls.
