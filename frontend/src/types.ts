export type RequestState =
  | "open"
  | "gathering"
  | "gaps_blocking"
  | "partner_kde_requested"
  | "extract_ready"
  | "submitted"
  | "escalated"
  | "closed";

export interface RequestSummary {
  id: string;
  target_lot_id: string;
  state: RequestState;
  opened_at: string;
  deadline_at: string;
  time_remaining_seconds: number;
  escalated: boolean;
  version: number;
}

export interface Gap {
  gap_type: "missing_kde" | "orphan_receiving" | "unlinked_transformation" | "broken_traceback";
  lot_id: string;
  cte_id?: string;
  detail: string;
}

export interface CTE {
  id: string;
  type: string;
  party_id: string;
  lot_id: string;
  event_date: string | null;
  ship_from?: string;
  ship_to?: string;
  shipment_link_id?: string;
  reference_doc_type?: string;
  reference_doc_number?: string;
  kde_payload: Record<string, unknown>;
}

export interface AuditEvent {
  id: number;
  occurred_at: string;
  actor: string;
  action: string;
  payload: Record<string, unknown>;
}

export interface RequestDetail extends RequestSummary {
  chain: {
    lot_ids: string[];
    ctes: CTE[];
    transformation_links: Array<{ output_lot_id: string; input_lot_id: string }>;
  };
  gaps: Gap[];
  kde_validations: Array<{
    cte_id: string;
    cte_type: string;
    complete: boolean;
    missing: string[];
    invalid: string[];
  }>;
  recall_readiness: {
    ready: boolean;
    blocking_gaps: Gap[];
    extract_rows: Array<Record<string, unknown>>;
  };
  drafts: {
    partner_kde_request: null | {
      status: "draft";
      narrative_body: string;
      missing_kdes: string[];
    };
    fda_summary: {
      status: "draft";
      narrative_body: string;
    };
  };
  audit: AuditEvent[];
}

export interface KPIs {
  request_count: number;
  readiness_within_24h_rate: number;
  escalation_rate: number;
  average_time_to_ready_seconds: number | null;
  gaps_by_type: Record<string, number>;
  target_lots_recall_ready_rate: number;
}
