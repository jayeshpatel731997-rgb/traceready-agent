import { render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";

const request = {
  id: "REQ-GAPS",
  target_lot_id: "lot-bag",
  state: "gaps_blocking",
  opened_at: "2026-07-19T08:00:00Z",
  deadline_at: "2026-07-20T08:00:00Z",
  time_remaining_seconds: 72000,
  escalated: false,
  version: 3,
};

const kpis = {
  request_count: 3,
  readiness_within_24h_rate: 33.3,
  escalation_rate: 33.3,
  average_time_to_ready_seconds: 5400,
  gaps_by_type: { missing_kde: 1, unlinked_transformation: 1 },
  target_lots_recall_ready_rate: 33.3,
};

const ctes = [
  ["harvest", "harvesting", "farm"],
  ["cool", "cooling", "cooler"],
  ["transform", "transformation", "processor"],
  ["receive-distributor", "receiving", "distributor"],
  ["receive-retailer", "receiving", "retailer"],
].map(([id, type, party_id], index) => ({
  id, type, party_id, lot_id: type === "transformation" ? "lot-bag" : "lot-raw",
  event_date: `2026-07-0${index + 1}`,
  kde_payload: {},
}));

const detail = {
  ...request,
  chain: { lot_ids: ["lot-bag", "lot-raw"], ctes, transformation_links: [] },
  gaps: [{ gap_type: "missing_kde", lot_id: "lot-bag", cte_id: "receive-distributor", detail: "missing: tlc_source" }],
  kde_validations: ctes.map((cte) => ({
    cte_id: cte.id, cte_type: cte.type,
    complete: cte.id !== "receive-distributor",
    missing: cte.id === "receive-distributor" ? ["tlc_source"] : [], invalid: [],
  })),
  recall_readiness: {
    ready: false,
    blocking_gaps: [],
    extract_rows: [{ event_date: "2026-07-01", cte_type: "harvesting", lot_id: "lot-raw" }],
  },
  drafts: {
    partner_kde_request: { status: "draft", narrative_body: "Please provide tlc_source.", missing_kdes: ["tlc_source"] },
    fda_summary: { status: "draft", narrative_body: "Draft FDA cover note: not ready." },
  },
  audit: [
    { id: 1, occurred_at: "2026-07-19T08:00:00Z", actor: "system", action: "request_opened", payload: {} },
    { id: 2, occurred_at: "2026-07-19T09:00:00Z", actor: "system", action: "transition:open->gathering", payload: { to_state: "gathering" } },
    { id: 3, occurred_at: "2026-07-19T09:01:00Z", actor: "system", action: "transition:gathering->gaps_blocking", payload: { to_state: "gaps_blocking" } },
  ],
};

describe("TraceReady main workspace", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const path = String(input);
      const body = path === "/requests" ? [request] : path === "/kpis" ? kpis : detail;
      return { ok: true, json: async () => body };
    }));
  });

  afterEach(() => vi.unstubAllGlobals());

  it("renders KPI, queue, chain, gaps, approval, drafts, and lifecycle from mock API data", async () => {
    render(<App />);
    expect((await screen.findAllByText("33.3%")).length).toBeGreaterThan(0);
    expect(screen.getByText(/Fully traceable and submittable within the FDA 24-hour window/i)).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Traceability chain" })).toBeInTheDocument();
    expect(screen.getByText("farm")).toBeInTheDocument();
    expect(screen.getByText("cooler")).toBeInTheDocument();
    expect(screen.getByText("processor")).toBeInTheDocument();
    expect(screen.getByText("distributor")).toBeInTheDocument();
    expect(screen.getByText("retailer")).toBeInTheDocument();
    expect(screen.getAllByText(/missing kde/i).length).toBeGreaterThan(0);
    expect(screen.getByRole("heading", { name: "Authorize partner KDE request" })).toBeInTheDocument();
    expect(screen.getByText("Please provide tlc_source.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Lifecycle & audit" })).toBeInTheDocument();
  });
});
