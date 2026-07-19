import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { api } from "./api";
import type { AuditEvent, CTE, KPIs, RequestDetail, RequestState, RequestSummary } from "./types";

const STATE_LABELS: Record<RequestState, string> = {
  open: "Open",
  gathering: "Gathering",
  gaps_blocking: "Gaps blocking",
  partner_kde_requested: "Partner KDEs requested",
  extract_ready: "Extract ready",
  submitted: "Submitted",
  escalated: "Escalated",
  closed: "Closed",
};

const CTE_DISPLAY_ORDER: Record<string, number> = {
  harvesting: 0,
  cooling: 1,
  initial_packing: 2,
  first_receiving: 3,
  shipping: 4,
  receiving: 5,
  transformation: 6,
};

function formatCountdown(seconds: number) {
  const overdue = seconds < 0;
  const absolute = Math.abs(Math.floor(seconds));
  const hours = Math.floor(absolute / 3600);
  const minutes = Math.floor((absolute % 3600) / 60);
  return `${overdue ? "Overdue by " : ""}${hours}h ${String(minutes).padStart(2, "0")}m`;
}

function useCountdown(deadline?: string) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 30_000);
    return () => window.clearInterval(timer);
  }, []);
  return deadline ? (new Date(deadline).getTime() - now) / 1000 : 0;
}

function StatusPill({ state }: { state: RequestState }) {
  return <span className={`status-pill status-${state}`}>{STATE_LABELS[state]}</span>;
}

function KPIGrid({ kpis }: { kpis: KPIs }) {
  const averageHours = kpis.average_time_to_ready_seconds == null
    ? "—"
    : `${(kpis.average_time_to_ready_seconds / 3600).toFixed(1)}h`;
  return (
    <section className="kpi-grid" aria-label="Recall readiness KPIs">
      <article className="kpi-card kpi-primary">
        <span className="kpi-eyebrow">Headline KPI</span>
        <strong>{kpis.readiness_within_24h_rate}%</strong>
        <p>Fully traceable and submittable within the FDA 24-hour window</p>
      </article>
      <article className="kpi-card">
        <span>Recall-ready lots</span>
        <strong>{kpis.target_lots_recall_ready_rate}%</strong>
        <small>Current deterministic readiness</small>
      </article>
      <article className="kpi-card">
        <span>Average time to ready</span>
        <strong>{averageHours}</strong>
        <small>Across requests reaching extract-ready</small>
      </article>
      <article className="kpi-card kpi-alert">
        <span>Escalation rate</span>
        <strong>{kpis.escalation_rate}%</strong>
        <small>{Object.values(kpis.gaps_by_type).reduce((sum, value) => sum + value, 0)} open gaps detected</small>
      </article>
    </section>
  );
}

function Queue({ requests, selectedId, onSelect }: {
  requests: RequestSummary[];
  selectedId?: string;
  onSelect: (id: string) => void;
}) {
  return (
    <aside className="queue-panel" aria-label="Recall request queue">
      <div className="section-heading">
        <div><span className="eyebrow">Active work</span><h2>Request queue</h2></div>
        <span className="count-badge">{requests.length}</span>
      </div>
      <div className="queue-list">
        {requests.map((request) => (
          <button
            key={request.id}
            className={`queue-item ${selectedId === request.id ? "is-selected" : ""} ${request.escalated ? "is-escalated" : ""}`}
            onClick={() => onSelect(request.id)}
            aria-pressed={selectedId === request.id}
          >
            <span className="queue-item-top"><b>{request.id}</b><StatusPill state={request.state} /></span>
            <span className="queue-lot">Target lot · {request.target_lot_id}</span>
            <span className="queue-deadline">
              <span aria-hidden="true">◷</span> {formatCountdown(request.time_remaining_seconds)} remaining
            </span>
          </button>
        ))}
      </div>
    </aside>
  );
}

function ChainView({ ctes, brokenCTEIds, brokenTransformationLots }: {
  ctes: CTE[];
  brokenCTEIds: Set<string>;
  brokenTransformationLots: Set<string>;
}) {
  return (
    <div className="chain-scroll" role="list" aria-label="Traceability chain">
      <div className="chain-line" aria-hidden="true" />
      {ctes.map((cte, index) => {
        const broken = brokenCTEIds.has(cte.id)
          || (cte.type === "transformation" && brokenTransformationLots.has(cte.lot_id));
        return (
          <article className={`chain-node ${broken ? "has-break" : ""}`} key={cte.id} role="listitem">
            <div className="node-index">{index + 1}</div>
            <div className="node-card">
              <span className="node-type">{cte.type.replaceAll("_", " ")}</span>
              <strong>{cte.party_id}</strong>
              <small>{cte.event_date ?? "Date missing"}</small>
              <span className="lot-chip">{cte.lot_id}</span>
              {broken && <span className="break-label">Break detected</span>}
            </div>
          </article>
        );
      })}
    </div>
  );
}

function ApprovalPanel({ detail, onComplete }: { detail: RequestDetail; onComplete: () => Promise<void> }) {
  const [approver, setApprover] = useState("");
  const [partner, setPartner] = useState("Distributor QA");
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const action = detail.state === "gaps_blocking" ? "request-kdes" : detail.state === "extract_ready" ? "submit" : null;

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (!action || !confirmed || !approver.trim()) return;
    setBusy(true); setError(""); setMessage("");
    const common = {
      approved_by: approver.trim(),
      approved_at: new Date().toISOString(),
      expected_version: detail.version,
      idempotency_key: `${action}-${detail.id}-${crypto.randomUUID()}`,
    };
    try {
      if (action === "request-kdes") await api.requestKDEs(detail.id, { ...common, partner });
      else await api.submit(detail.id, common);
      setMessage(action === "submit" ? "FDA extract submission recorded with your approval." : "Partner request recorded with your approval.");
      setConfirmed(false);
      await onComplete();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Action failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className={`approval-card ${action === "submit" ? "certification" : ""}`}>
      <div className="approval-icon" aria-hidden="true">✓</div>
      <div>
        <span className="eyebrow">Human sign-off required</span>
        <h3>{action === "submit" ? "Certify records to the FDA" : action === "request-kdes" ? "Authorize partner KDE request" : "No gated action available"}</h3>
        <p>{action === "submit"
          ? "This action certifies the sortable extract. It cannot proceed without your attributable approval."
          : action === "request-kdes"
            ? "Approve the drafted request before any partner communication is recorded."
            : "The current lifecycle state does not allow an external action."}</p>
      </div>
      {action && (
        <form onSubmit={handleSubmit} className="approval-form">
          <label>Named approver<input value={approver} onChange={(event) => setApprover(event.target.value)} placeholder="Your full name or accountable ID" required /></label>
          {action === "request-kdes" && <label>Responsible partner<input value={partner} onChange={(event) => setPartner(event.target.value)} required /></label>}
          <label className="check-label"><input type="checkbox" checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} /> I understand and authorize this consequential action.</label>
          <button className="primary-action" disabled={!confirmed || !approver.trim() || busy}>
            {busy ? "Recording approval…" : action === "submit" ? "Approve & submit extract" : "Approve & request KDEs"}
          </button>
        </form>
      )}
      <div className="action-message" aria-live="polite">{error && <span className="error-text">{error}</span>}{message}</div>
    </section>
  );
}

function Lifecycle({ events, current }: { events: AuditEvent[]; current: RequestState }) {
  const states = ["open", ...events.filter((event) => event.action.startsWith("transition:")).map((event) => String(event.payload.to_state))];
  return (
    <section className="panel">
      <div className="section-heading"><div><span className="eyebrow">Governed progression</span><h3>Lifecycle & audit</h3></div><StatusPill state={current} /></div>
      <div className="lifecycle-track" aria-label={`Lifecycle: ${states.join(" to ")}`}>
        {states.map((state, index) => <span key={`${state}-${index}`} className={state === "escalated" ? "life-escalated" : ""}>{state.replaceAll("_", " ")}</span>)}
      </div>
      <ol className="audit-list">
        {events.slice().reverse().map((event) => (
          <li key={event.id}><span className="audit-dot" /><div><b>{event.action.replaceAll("_", " ")}</b><small>{event.actor} · {new Date(event.occurred_at).toLocaleString()}</small></div></li>
        ))}
      </ol>
    </section>
  );
}

function Detail({ detail, onRefresh }: { detail: RequestDetail; onRefresh: () => Promise<void> }) {
  const countdown = useCountdown(detail.deadline_at);
  const brokenCTEIds = useMemo(
    () => new Set(detail.gaps.flatMap((gap) => gap.cte_id ? [gap.cte_id] : [])),
    [detail.gaps],
  );
  const brokenTransformationLots = useMemo(
    () => new Set(detail.gaps.filter((gap) => gap.gap_type === "unlinked_transformation").map((gap) => gap.lot_id)),
    [detail.gaps],
  );
  const displayCTEs = useMemo(() => detail.chain.ctes.slice().sort((left, right) => {
    const dateOrder = String(left.event_date ?? "").localeCompare(String(right.event_date ?? ""));
    return dateOrder || (CTE_DISPLAY_ORDER[left.type] ?? 99) - (CTE_DISPLAY_ORDER[right.type] ?? 99) || left.id.localeCompare(right.id);
  }), [detail.chain.ctes]);
  const [tab, setTab] = useState<"overview" | "extract">("overview");
  return (
    <main className="detail-column">
      <header className={`request-hero ${detail.escalated ? "hero-escalated" : ""}`}>
        <div><span className="eyebrow">FDA traceability request</span><h1>{detail.id}</h1><p>Target lot <b>{detail.target_lot_id}</b> · version {detail.version}</p></div>
        <div className="deadline-block"><span>24-hour deadline</span><strong>{formatCountdown(countdown)}</strong><small>{new Date(detail.deadline_at).toLocaleString()}</small></div>
      </header>

      <nav className="tab-bar" aria-label="Request detail sections">
        <button className={tab === "overview" ? "active" : ""} onClick={() => setTab("overview")}>Chain & gaps</button>
        <button className={tab === "extract" ? "active" : ""} onClick={() => setTab("extract")}>Extract preview</button>
      </nav>

      {tab === "overview" ? <>
        <section className="panel chain-panel">
          <div className="section-heading"><div><span className="eyebrow">One-up, one-down</span><h2>Traceability chain</h2></div><span className={`readiness ${detail.recall_readiness.ready ? "is-ready" : "is-blocked"}`}>{detail.recall_readiness.ready ? "Recall-ready" : `${detail.gaps.length} blocking gaps`}</span></div>
          <ChainView
            ctes={displayCTEs}
            brokenCTEIds={brokenCTEIds}
            brokenTransformationLots={brokenTransformationLots}
          />
        </section>

        <div className="two-column">
          <section className="panel">
            <div className="section-heading"><div><span className="eyebrow">Deterministic findings</span><h3>Blocking gaps</h3></div><span className="count-badge">{detail.gaps.length}</span></div>
            {detail.gaps.length ? <ul className="gap-list">{detail.gaps.map((gap, index) => <li key={`${gap.gap_type}-${index}`}><span className="gap-icon">!</span><div><b>{gap.gap_type.replaceAll("_", " ")}</b><p>{gap.detail}</p><small>{gap.cte_id ?? gap.lot_id}</small></div></li>)}</ul> : <div className="empty-state"><b>No blocking gaps</b><span>The deterministic chain and KDE rules passed.</span></div>}
          </section>
          <section className="panel">
            <div className="section-heading"><div><span className="eyebrow">Per-event verification</span><h3>KDE completeness</h3></div></div>
            <div className="validation-list">{detail.kde_validations.map((item) => <div key={item.cte_id}><span className={`validation-mark ${item.complete ? "complete" : "incomplete"}`}>{item.complete ? "✓" : "!"}</span><div><b>{item.cte_type.replaceAll("_", " ")}</b><small>{item.complete ? "All required KDEs present" : `Missing: ${item.missing.join(", ") || "—"} · Invalid: ${item.invalid.join(", ") || "—"}`}</small></div></div>)}</div>
          </section>
        </div>

        <ApprovalPanel detail={detail} onComplete={onRefresh} />

        <div className="two-column drafts-row">
          <section className="panel draft-card"><span className="draft-badge">Draft</span><span className="eyebrow">Partner communication</span><h3>KDE request</h3><p>{detail.drafts.partner_kde_request?.narrative_body ?? "No partner request is needed for this record set."}</p></section>
          <section className="panel draft-card"><span className="draft-badge">Draft</span><span className="eyebrow">FDA cover note</span><h3>Submission summary</h3><p>{detail.drafts.fda_summary.narrative_body}</p></section>
        </div>
        <Lifecycle events={detail.audit} current={detail.state} />
      </> : (
        <section className="panel extract-panel">
          <div className="section-heading"><div><span className="eyebrow">Sortable deliverable</span><h2>FDA extract preview</h2></div><span>{detail.recall_readiness.extract_rows.length} rows</span></div>
          {detail.recall_readiness.extract_rows.length ? <div className="table-scroll"><table><thead><tr>{Object.keys(detail.recall_readiness.extract_rows[0]).slice(0, 7).map((key) => <th key={key}>{key.replaceAll("_", " ")}</th>)}</tr></thead><tbody>{detail.recall_readiness.extract_rows.slice(0, 6).map((row, index) => <tr key={index}>{Object.keys(detail.recall_readiness.extract_rows[0]).slice(0, 7).map((key) => <td key={key}>{String(row[key] ?? "")}</td>)}</tr>)}</tbody></table></div> : <div className="empty-state">No extract rows available.</div>}
        </section>
      )}
    </main>
  );
}

export default function App() {
  const [requests, setRequests] = useState<RequestSummary[]>([]);
  const [kpis, setKPIs] = useState<KPIs | null>(null);
  const [selectedId, setSelectedId] = useState<string>();
  const [detail, setDetail] = useState<RequestDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadOverview = useCallback(async () => {
    const [nextRequests, nextKPIs] = await Promise.all([api.listRequests(), api.getKPIs()]);
    setRequests(nextRequests); setKPIs(nextKPIs);
    setSelectedId((current) => current ?? nextRequests.find((item) => item.state === "gaps_blocking")?.id ?? nextRequests[0]?.id);
  }, []);

  const loadDetail = useCallback(async (id: string) => {
    setDetail(await api.getRequest(id));
  }, []);

  useEffect(() => {
    loadOverview().catch((caught) => setError(caught instanceof Error ? caught.message : "Could not load TraceReady")).finally(() => setLoading(false));
  }, [loadOverview]);

  useEffect(() => {
    if (selectedId) loadDetail(selectedId).catch((caught) => setError(caught instanceof Error ? caught.message : "Could not load request"));
  }, [selectedId, loadDetail]);

  async function refresh() {
    await loadOverview();
    if (selectedId) await loadDetail(selectedId);
  }

  if (loading) return <div className="center-state"><div className="spinner" /><h1>Loading recall workspace</h1><p>Running deterministic readiness checks…</p></div>;
  if (error) return <div className="center-state error-state"><span>!</span><h1>TraceReady could not load</h1><p>{error}</p><button onClick={() => window.location.reload()}>Retry</button></div>;
  if (!kpis || !requests.length) return <div className="center-state"><h1>No traceability requests</h1><p>The queue is clear.</p></div>;

  return (
    <div className="app-shell">
      <header className="topbar"><a className="brand" href="#top"><span className="brand-mark">TR</span><span><b>TraceReady</b><small>Governed recall workspace</small></span></a><div className="system-state"><span className="pulse" /> Deterministic rules online</div></header>
      <div id="top" className="page-intro"><div><span className="eyebrow">Recall command center</span><h1>Traceability under the clock</h1><p>Assemble the lot chain, close deterministic gaps, and certify the FDA extract with attributable human approval.</p></div><div className="compliance-note"><b>24h</b><span>FDA response window</span></div></div>
      <KPIGrid kpis={kpis} />
      <div className="workspace-grid">
        <Queue requests={requests} selectedId={selectedId} onSelect={setSelectedId} />
        {detail ? <Detail detail={detail} onRefresh={refresh} /> : <div className="panel detail-skeleton">Select a request to inspect its traceability chain.</div>}
      </div>
      <footer>Synthetic, non-commercial portfolio prototype · No real partner or FDA data</footer>
    </div>
  );
}
