"use client";

import { useCallback, useEffect, useRef, useState } from "react";

export const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "") + "/api/v1";
const TOKEN_KEY = "dz_token";
const USER_KEY = "dz_user";

export type User = { id: string; email: string; name: string; role: string; org_id: string };

export class ApiError extends Error {
  status: number;
  rule?: string;
  constructor(status: number, message: string, rule?: string) {
    super(message);
    this.status = status;
    this.rule = rule;
  }
}

export const session = {
  token: () => (typeof window === "undefined" ? null : localStorage.getItem(TOKEN_KEY)),
  user: (): User | null => {
    if (typeof window === "undefined") return null;
    try { return JSON.parse(localStorage.getItem(USER_KEY) || "null"); } catch { return null; }
  },
  set: (token: string, user: User) => { localStorage.setItem(TOKEN_KEY, token); localStorage.setItem(USER_KEY, JSON.stringify(user)); },
  clear: () => { localStorage.removeItem(TOKEN_KEY); localStorage.removeItem(USER_KEY); },
};

function detailMessage(detail: unknown): { message: string; rule?: string } {
  if (typeof detail === "string") return { message: detail };
  if (Array.isArray(detail)) {
    return { message: detail.map((d: { loc?: string[]; msg?: string }) => `${(d.loc || []).slice(1).join(".")}: ${d.msg}`).join("; ") };
  }
  if (detail && typeof detail === "object") {
    const d = detail as { message?: string; rule?: string };
    return { message: d.message || "Request blocked by policy", rule: d.rule };
  }
  return { message: "Request failed" };
}

const REQUEST_TIMEOUT_MS = 18_000;

async function unavailableMessage(): Promise<string> {
  const url = API_BASE.replace(/\/api\/v1$/, "") + "/health";
  try {
    const health = await fetch(url, { cache: "no-store", signal: AbortSignal.timeout(3000) });
    if (health.ok) {
      const status = await health.json();
      if (status.storage_ready === false) return "The API is starting and waiting for its database. Try again shortly.";
      return "The API is reachable, but this request failed. Check your connection and try again.";
    }
    return "The API is temporarily unavailable. If it is waking up, try again shortly.";
  } catch {
    try {
      await fetch(url, { mode: "no-cors", cache: "no-store", signal: AbortSignal.timeout(3000) });
      return "The API host responded, but the browser could not read the response. A gateway or CORS error may be blocking access.";
    } catch {
      return "The API host did not respond. Render may be waking the backend. Try again shortly.";
    }
  }
}

async function send(path: string, init: RequestInit & { json?: unknown } = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  const token = session.token();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  let body = init.body;
  if (init.json !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(init.json);
  }
  const retryRead = (!init.method || init.method === "GET") && !init.signal;
  let res: Response;
  for (let attempt = 0; ; attempt++) {
    const timeout = AbortSignal.timeout(REQUEST_TIMEOUT_MS);
    const signal = init.signal ? AbortSignal.any([timeout, init.signal]) : timeout;
    try {
      res = await fetch(API_BASE + path, { ...init, headers, body, signal });
    } catch {
      if (init.signal?.aborted) throw new ApiError(0, "The API request timed out.");
      if (!retryRead || attempt !== 0) {
        throw new ApiError(0, timeout.aborted
          ? "The API did not respond in time. The database may be busy or the backend may be waking up."
          : await unavailableMessage());
      }
      await new Promise(resolve => setTimeout(resolve, 1200));
      continue;
    }
    if (!retryRead || attempt !== 0 || ![502, 503, 504].includes(res.status)) break;
    const retrySeconds = Number(res.headers.get("Retry-After")) || 1;
    await new Promise(resolve => setTimeout(resolve, Math.max(0, Math.min(retrySeconds, 3)) * 1000));
  }
  if (res.status === 401 && token && !path.startsWith("/auth/")) {
    session.clear();
    if (typeof window !== "undefined") window.dispatchEvent(new Event("storage"));
  }
  if (!res.ok) {
    let detail: unknown;
    try { detail = (await res.json()).detail; } catch { /* gateway returned a non-JSON body */ }
    if (detail === undefined && [502, 503, 504].includes(res.status)) {
      detail = "The API is temporarily unavailable. If it is waking up, try again shortly.";
    }
    const { message, rule } = detailMessage(detail ?? (res.statusText || `HTTP ${res.status}`));
    throw new ApiError(res.status, message, rule);
  }
  return res;
}

export async function request<T>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const res = await send(path, init);
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const api = {
  get: <T,>(p: string) => request<T>(p),
  post: <T,>(p: string, json?: unknown) => request<T>(p, { method: "POST", json: json ?? {} }),
  put: <T,>(p: string, json: unknown) => request<T>(p, { method: "PUT", json }),
  patch: <T,>(p: string) => request<T>(p, { method: "PATCH" }),
  del: <T,>(p: string) => request<T>(p, { method: "DELETE" }),
  upload: <T,>(p: string, file: File) => { const f = new FormData(); f.append("file", file); return request<T>(p, { method: "POST", body: f }); },
};

export async function downloadFile(path: string, filename: string) {
  const res = await send(path);
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url; a.download = filename; a.click();
  URL.revokeObjectURL(url);
}

/** Minimal data hook: loading / error / data / reload. No fake fallback data. */
export function useApi<T>(path: string | null) {
  const [result, setResult] = useState<{ path: string; data: T | null; error: ApiError | null } | null>(null);
  const seq = useRef(0);
  const load = useCallback(() => {
    if (!path) return;
    const current = ++seq.current;
    return api.get<T>(path).then(
      (data) => {
        if (current === seq.current) setResult({ path, data, error: null });
      },
      (error: ApiError) => {
        if (current === seq.current) {
          setResult((previous) => ({ path, data: previous?.path === path ? previous.data : null, error }));
        }
      },
    );
  }, [path]);
  const invalidate = useCallback(() => { ++seq.current; }, []);
  useEffect(() => {
    void load();
    return invalidate;
  }, [load, invalidate]);
  const visible = result?.path === path ? result : null;
  return { data: visible?.data ?? null, error: visible?.error ?? null, loading: !!path && !visible, reload: load };
}

/* ---------- API types (mirroring the FastAPI OpenAPI responses) ---------- */
export type Invoice = {
  id: string; case_id?: string; invoice_number: string; buyer_id: string; buyer_name: string; buyer_verification?: string | null;
  amount: string; paid_amount: string; outstanding: string; issue_date: string; due_date: string; days_overdue: number; status: string;
  document_id?: string | null;
};
export type Payment = { id: string; invoice_id: string; invoice_number?: string; amount: string; payment_date: string; reference: string; method: string; status: string; notes?: string | null };
export type DocumentRec = {
  id: string; filename: string; size: number; sha256: string; status: string; quarantined: boolean; invoice_id: string | null;
  extracted: { invoice_number?: string; issue_date?: string; due_date?: string; buyer_name?: string; amount?: string; buyer_gstin?: string; missing_fields: string[]; confidence: number };
  findings: { rule: string; severity: string; snippet: string }[];
  blocked_actions: { rule: string; attempted_tool: string; snippet: string; executed: boolean; reason?: string }[];
  text_preview?: string; created_at: string;
};
export type AgentEvent = { id: string; case_id: string | null; agent: string; tool: string; status: string; summary: string; detail: Record<string, unknown>; risk: string; rule?: string; created_at: string };
export type CaseSummary = { id: string; title: string; status: string; invoice_number: string; buyer_name: string; outstanding: string; days_overdue: number; plan_version: number; strategy?: string | null; created_at: string };
export type PlanStep = { day: number; date: string; action: string; tool: string; rationale: string; status: string };
export type Plan = { strategy: string; steps: PlanStep[]; outstanding: string; days_overdue: number; statutory_interest: string; buyer_verification: string };
export type Message = { id: string; direction: "inbound" | "outbound"; kind: string; channel: string; to?: string; subject?: string; body: string; created_at: string; delivery?: string; classification?: { labels: string[] } };
export type Installment = { due_date: string; amount: string };
export type Approval = { id: string; case_id: string; invoice_id: string; kind: string; status: string; risk: string; title: string; summary: string; proposal: { offer: string; discount_pct: number; outstanding: string; rationale?: string; installments?: Installment[] }; recommended: string; created_at: string; decided_by?: string; note?: string };
export type Buyer = { id: string; name: string; domain?: string | null; email?: string | null; verification?: { status: string; matched_name?: string; domain?: string; confidence?: number; website?: string; linkedin?: string; description?: string; employee_count?: string | number; year_founded?: number } | null; risk?: { score: number; band: string; reasons: string[]; method: string } };
export type CaseDetail = {
  case: { id: string; title: string; status: string; plan: Plan | null; plan_version: number; plan_history?: { version: number; replaced_because: string }[]; plan_reason?: string; dispute?: { terms: string[] }; settlement?: { amount: string; discount_pct: number; approved_by?: string | null; auto_approved: boolean; installments?: Installment[] } };
  invoice: Invoice; buyer: Buyer; interest: { interest: string; days: number; rate_pa: string; eligible: boolean; appointed_day: string };
  payments: Payment[]; messages: Message[]; approvals: Approval[]; events: AgentEvent[]; reports: { id: string; sha256: string; created_at: string; bytes: number }[];
};
export type Graph = { nodes: { id: string; kind: string; label: string; source: string; status: string; data: Record<string, unknown> }[]; edges: { from: string; to: string; relation: string }[] };
export type Dashboard = {
  empty: boolean; totals: { invoiced: string; recovered: string; outstanding: string; overdue: string; disputed: string };
  counts: { invoices: number; cases: number; pending_approvals: number; blocked_actions: number };
  aging: Record<string, string>; recoveries: { date: string; amount: string }[]; cases_by_status: Record<string, number>; recent_events: AgentEvent[];
};
export type Automation = { id: string; name: string; event: string; enabled: boolean; runs: number; last_run: string | null; last_status: string | null };
export type Integration = { name: string; key: string; configured: boolean; status: "verified" | "configured" | "unavailable" | "simulated"; purpose: string; last_call: { at: string; status: string; summary: string } | null };
export type AgentInfo = { name: string; tools: { name: string; risk: string; mutates: boolean; description: string }[]; calls: number; ok: number; blocked: number; needs_approval: number; errors: number };
export type EvalRun = { id: string; created_at: string; passed: number; total: number; suites: Record<string, { passed: number; total: number; cases: { name: string; pass: boolean; detail?: string }[] }> };
export type DemoResult = { case_id: string; invoice_id: string; report_id: string; verified: boolean; awaiting_approval: string | null; steps: { step: number; name: string; ok: boolean; summary: string }[] };
export type ReportRec = { id: string; case_id: string; title: string; sha256: string; bytes: number; created_at: string };

type RecoveryJob<T> = {
  id: string;
  status: "queued" | "running" | "completed" | "failed";
  phase: string;
  result: T | null;
  error: string | null;
};

export async function runRecoveryJob<T>(path: string, input: unknown, progress: (phase: string) => void): Promise<T> {
  let job = await api.post<RecoveryJob<T>>(path, input);
  let unavailable = 0;
  while (job.status === "queued" || job.status === "running") {
    progress(job.phase);
    await new Promise(resolve => setTimeout(resolve, 1500));
    try {
      job = await request<RecoveryJob<T>>(`/recovery/jobs/${job.id}`, {
        cache: "no-store",
        signal: AbortSignal.timeout(10000),
      });
      unavailable = 0;
    } catch (error) {
      if (!(error instanceof ApiError) || (error.status > 0 && error.status < 500)) throw error;
      if (++unavailable >= 5) {
        throw new Error("Status is temporarily unavailable. Run recovery again to reconnect to an active job.");
      }
    }
  }
  if (job.status === "failed" || job.result === null) {
    throw new Error(job.error || "Recovery finished without a result.");
  }
  return job.result;
}
