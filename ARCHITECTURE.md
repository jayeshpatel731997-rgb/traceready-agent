# Architecture

Phase 1 is a deterministic Python core: typed SQLAlchemy domain records feed pure KDE validation, explicit graph traversal, and recall-readiness assembly. Stable outputs make every decision reproducible.

AI is excluded from completeness, continuity, and readiness decisions. Later phases may use structured AI only to extract candidate KDEs and draft text. Consequential actions will require approval and append-only audit.

## Phase 2 data flow

Partner text → per-CTE Pydantic extraction → confidence gate → canonical `CTERecord` → unchanged deterministic validation/graph/readiness → narrative-only draft. The mock and dormant real clients implement the same narrow interface; neither receives a tool capable of matching records or changing readiness.
