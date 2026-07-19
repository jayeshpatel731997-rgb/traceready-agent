import type { KPIs, RequestDetail, RequestSummary } from "./types";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: string } | null;
    throw new Error(body?.detail ?? `Request failed with status ${response.status}`);
  }
  return response.json() as Promise<T>;
}

export const api = {
  listRequests: () => request<RequestSummary[]>("/requests"),
  getRequest: (id: string) => request<RequestDetail>(`/requests/${id}`),
  getKPIs: () => request<KPIs>("/kpis"),
  requestKDEs: (id: string, body: Record<string, unknown>) =>
    request(`/requests/${id}/request-kdes`, { method: "POST", body: JSON.stringify(body) }),
  submit: (id: string, body: Record<string, unknown>) =>
    request(`/requests/${id}/submit`, { method: "POST", body: JSON.stringify(body) }),
  advance: (id: string, expectedVersion: number) =>
    request(`/requests/${id}/advance`, {
      method: "POST",
      body: JSON.stringify({ expected_version: expectedVersion }),
    }),
};
