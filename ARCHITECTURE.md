# TraceReady architecture

TraceReady separates probabilistic document assistance from deterministic regulatory workflow decisions. The same Phase 1 rules and Phase 3 lifecycle service power the offline demo, FastAPI, React workspace, and container stack.

## System flow and AI boundary

```mermaid
flowchart TB
    subgraph AI[Probabilistic boundary]
      DOC[Messy synthetic partner document] --> EX[Structured candidate-field extraction]
      DR[Draft partner request / FDA cover text]
    end

    subgraph DET[Deterministic decision boundary]
      EX --> CG[Confidence gate: uncertain values withheld]
      CG --> NM[Identifier and date normalization]
      NM --> KV[KDE-per-CTE validation]
      KV --> SM[Shipment match: key + TLC + endpoints + chronology]
      SM --> GR[Backward/forward lot graph + transformation links]
      GR --> RR[Recall readiness + sortable rows]
      RR --> LC[Versioned 24-hour lifecycle + 4-hour escalation]
      LC --> AP[Approval and idempotency gate]
      AP --> OUT[Recorded partner request / FDA submission]
      LC --> AU[Append-only audit]
    end

    DR -. prose only .-> AP
```

`MockAIClient` is the offline default. A dormant OpenAI adapter is isolated behind `OPENAI_API_KEY`; tests, screenshots, demo, and compose do not require it. Model output cannot determine completeness, create an edge, mark a chain continuous, decide readiness, approve an action, or mutate lifecycle state.

## Deterministic core

- KDE validation selects an explicit CTE profile and returns stable missing/invalid fields.
- Shipment/receiving edges require the same normalized correlation key and TLC, exact normalized endpoints, and valid chronology. Proximity and fuzzy similarity never create a link.
- Transformation edges are explicit output/input lot pairs. Output lots with no valid inputs block traceback.
- Traversal follows both traceback and traceforward edges with stable ordering and safe cycle handling.
- Recall readiness combines KDE blockers, graph gaps, and the configured demonstration route into sortable extract rows.

## Governed lifecycle

`TraceabilityRequestService.transition` is the single state-assignment choke point. The transition map governs `open → gathering → gaps_blocking/ extract_ready`, remediation, escalation, submission, and closure. Partner KDE requests and FDA submission require:

- a legal source state;
- a non-reserved human `approved_by` identity;
- an approval timestamp within the request lifetime and not in the future;
- a scoped idempotency key; and
- the current optimistic-concurrency version.

FastAPI delegates to that service and exposes no generic state-transition route. The React UI presents the gate but cannot weaken it. Audit events record actor, time, action, scope, and payload; application code provides no update/delete path.

## Runtime topology

Local development uses Uvicorn on port 8000 and Vite on 5173. In compose, an Nginx frontend serves the production React bundle on host port 5173 and proxies `/requests` and `/kpis` to the internal backend service. GitHub Actions separately runs Python tests, frontend tests/build, and `docker compose build`.

SQLite and an in-memory seeded API are appropriate only for this portfolio demonstration. The SQLAlchemy models remain Postgres-ready, but database deployment, authentication, authorization, durable queues, real partner integrations, and database-enforced audit immutability are intentionally out of scope.
