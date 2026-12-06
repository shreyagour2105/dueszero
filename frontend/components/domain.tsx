"use client";

import { useMemo, useState } from "react";
import type { AgentEvent, Buyer, Graph, Message, Plan } from "@/lib/api";
import { date, inr, time, title } from "@/lib/format";
import { cn } from "@/lib/utils";
import { Badge, Empty, Mono, StatusBadge } from "@/components/ui";

const AGENT_COLOR: Record<string, string> = {
  reconciliation: "#245a73", investigation: "#5b4b8a", planning: "#8a5a00", communication: "#193d32", negotiation: "#a3322b", compliance: "#4a5a50", automation: "#69746c",
};

export function Timeline({ events, compact = false }: { events: AgentEvent[]; compact?: boolean }) {
  const [open, setOpen] = useState<string | null>(null);
  if (!events.length) return <Empty title="No agent activity yet" body="Activity appears here as agents run tools on your cases." />;
  return (
    <ol className="relative">
      {events.map((e) => (
        <li key={e.id} className="relative pl-6 pb-3 last:pb-0">
          <span aria-hidden className="absolute left-[5px] top-2 bottom-0 w-px bg-line" />
          <span aria-hidden className="absolute left-0 top-1.5 size-[11px] rounded-full border-2 bg-surface" style={{ borderColor: AGENT_COLOR[e.agent] || "#69746c" }} />
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span className="text-xs font-medium capitalize" style={{ color: AGENT_COLOR[e.agent] || "#69746c" }}>{e.agent}</span>
            <Mono>{e.tool}</Mono>
            <StatusBadge status={e.status} />
            {e.rule && e.status !== "ok" && <Badge tone="neutral">{e.rule}</Badge>}
            <span className="text-xs text-muted ml-auto">{time(e.created_at)}</span>
          </div>
          <p className="text-[13px] text-ink mt-0.5">{e.summary}</p>
          {!compact && Object.keys(e.detail || {}).length > 0 && (
            <>
              <button onClick={() => setOpen(open === e.id ? null : e.id)} className="text-xs text-muted underline underline-offset-2 mt-0.5" aria-expanded={open === e.id}>
                {open === e.id ? "Hide detail" : "Show detail"}
              </button>
              {open === e.id && <pre className="mt-1.5 p-2 bg-bg border border-line rounded-md text-[11px] overflow-x-auto font-mono">{JSON.stringify(e.detail, null, 2)}</pre>}
            </>
          )}
        </li>
      ))}
    </ol>
  );
}

export function PlanView({ plan, version, reason }: { plan: Plan | null; version: number; reason?: string }) {
  if (!plan) return <Empty title="No recovery plan yet" body="Generate a plan once the buyer has been investigated." />;
  return (
    <div>
      <div className="flex flex-wrap items-center gap-2 mb-3">
        <Badge tone="info">Plan v{version}</Badge>
        <Badge tone={plan.strategy === "dispute_resolution" ? "bad" : plan.strategy === "firm_recovery" ? "warn" : "good"}>{title(plan.strategy)}</Badge>
        <span className="text-xs text-muted">Outstanding {inr(plan.outstanding)} · {plan.days_overdue} days overdue · statutory interest {inr(plan.statutory_interest)}</span>
      </div>
      {reason && <p className="text-xs text-muted mb-3">Last change: {reason}</p>}
      <ol className="border border-line rounded-md divide-y divide-line">
        {plan.steps.map((s, i) => (
          <li key={i} className="flex gap-3 px-3 py-2.5">
            <span className="w-14 shrink-0 text-xs text-muted font-mono">Day {s.day}</span>
            <div className="flex-1">
              <p className="text-[13px] text-ink">{s.action}</p>
              <p className="text-xs text-muted">{s.rationale}</p>
            </div>
            <StatusBadge status={s.status} />
          </li>
        ))}
      </ol>
    </div>
  );
}

export function MessageThread({ messages }: { messages: Message[] }) {
  if (!messages.length) return <Empty title="No messages yet" body="Send an authorised reminder or simulate a buyer reply." />;
  return (
    <ul className="space-y-3">
      {messages.map((m) => (
        <li key={m.id} className={cn("max-w-[85%] border rounded-lg px-3 py-2.5", m.direction === "outbound" ? "ml-auto bg-accent-soft border-[#cfe6a3]" : "bg-surface border-line")}>
          <div className="flex items-center gap-2 text-xs text-muted mb-1">
            <span className="font-medium text-ink">{m.direction === "outbound" ? "DuesZero to buyer" : "Buyer reply"}</span>
            <span>{time(m.created_at)}</span>
            {m.classification?.labels.map((l) => <Badge key={l} tone={l === "dispute" ? "bad" : "info"}>{title(l)}</Badge>)}
          </div>
          {m.subject && <p className="text-[13px] font-medium">{m.subject}</p>}
          <p className="text-[13px] whitespace-pre-wrap text-ink/90">{m.body}</p>
          {m.delivery && <p className="text-[11px] text-muted mt-1.5">{m.delivery}</p>}
        </li>
      ))}
    </ul>
  );
}

const KIND_COL: Record<string, number> = { document: 0, invoice: 1, payment: 2, company_verification: 2, public_evidence: 2, communication: 2, settlement: 3 };
const KIND_FILL: Record<string, string> = { document: "#e8ece6", invoice: "#193d32", payment: "#eaf5d3", company_verification: "#e1eef3", public_evidence: "#e1eef3", communication: "#fbf1d9", settlement: "#b9e36d" };

export function EvidenceGraph({ graph }: { graph: Graph }) {
  const [sel, setSel] = useState<string | null>(null);
  const layout = useMemo(() => {
    const cols: Record<number, typeof graph.nodes> = {};
    graph.nodes.forEach((n) => { (cols[KIND_COL[n.kind] ?? 2] ||= []).push(n); });
    const pos: Record<string, { x: number; y: number }> = {};
    const rows = Math.max(1, ...Object.values(cols).map((c) => c.length));
    const H = Math.max(260, rows * 64 + 40);
    Object.entries(cols).forEach(([c, ns]) => ns.forEach((n, i) => { pos[n.id] = { x: 90 + Number(c) * 250, y: (H / (ns.length + 1)) * (i + 1) }; }));
    return { pos, H };
  }, [graph]);
  const selected = graph.nodes.find((n) => n.id === sel);
  if (!graph.nodes.length) return <Empty title="No evidence yet" body="Evidence nodes are created as agents reconcile, investigate and communicate." />;
  return (
    <div className="grid lg:grid-cols-[1fr_280px] gap-4">
      <div className="border border-line rounded-md bg-surface overflow-x-auto">
        <svg role="img" aria-label={`Evidence graph with ${graph.nodes.length} nodes and ${graph.edges.length} links`} width={850} height={layout.H} className="min-w-[850px]">
          <defs><marker id="arr" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0L8 4L0 8z" fill="#9aa49c" /></marker></defs>
          {graph.edges.map((e, i) => {
            const a = layout.pos[e.from], b = layout.pos[e.to];
            if (!a || !b) return null;
            const mx = (a.x + b.x) / 2;
            return (
              <g key={i}>
                <path d={`M${a.x + 70} ${a.y} C ${mx} ${a.y}, ${mx} ${b.y}, ${b.x - 70} ${b.y}`} fill="none" stroke="#b9c1b7" strokeWidth={1.2} markerEnd="url(#arr)" />
                <text x={mx} y={(a.y + b.y) / 2 - 4} fontSize={10} fill="#69746c" textAnchor="middle">{e.relation}</text>
              </g>
            );
          })}
          {graph.nodes.map((n) => {
            const p = layout.pos[n.id];
            const dark = n.kind === "invoice";
            return (
              <g key={n.id} transform={`translate(${p.x - 70},${p.y - 20})`} tabIndex={0} role="button" aria-label={`${n.kind}: ${n.label}`} onClick={() => setSel(n.id)}
                onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && setSel(n.id)} className="cursor-pointer outline-none">
                <rect width={140} height={40} rx={5} fill={KIND_FILL[n.kind] || "#fff"} stroke={sel === n.id ? "#193d32" : n.status === "unverified" ? "#a3322b" : "#cdd3cb"} strokeWidth={sel === n.id ? 2 : 1} />
                <text x={8} y={16} fontSize={10} fill={dark ? "#b9e36d" : "#69746c"}>{title(n.kind)}</text>
                <text x={8} y={30} fontSize={11} fontWeight={500} fill={dark ? "#fff" : "#202723"}>{n.label.length > 22 ? n.label.slice(0, 21) + "…" : n.label}</text>
              </g>
            );
          })}
        </svg>
      </div>
      <aside className="border border-line rounded-md bg-surface p-3 text-[13px]" aria-live="polite">
        {selected ? (
          <>
            <p className="text-xs text-muted">{title(selected.kind)}</p>
            <p className="font-semibold">{selected.label}</p>
            <div className="mt-1 flex gap-1.5"><StatusBadge status={selected.status} /><Badge>{selected.source}</Badge></div>
            <pre className="mt-2 p-2 bg-bg border border-line rounded-md text-[11px] overflow-auto max-h-64 font-mono">{JSON.stringify(selected.data, null, 2)}</pre>
          </>
        ) : <p className="text-muted">Select a node to inspect its source and data.</p>}
      </aside>
    </div>
  );
}

export function BuyerCard({ buyer }: { buyer: Buyer }) {
  const v = buyer.verification;
  return (
    <div className="space-y-3 text-[13px]">
      <div className="flex items-center gap-2">
        <h3 className="font-semibold text-[14px]">{buyer.name}</h3>
        <StatusBadge status={v?.status || "unverified"} />
      </div>
      <dl className="grid grid-cols-[120px_1fr] gap-y-1.5">
        <dt className="text-muted">Domain</dt><dd>{buyer.domain || "-"}</dd>
        <dt className="text-muted">Email</dt><dd>{buyer.email || "-"}</dd>
        {v?.status === "verified" && <>
          <dt className="text-muted">Matched company</dt><dd>{v.matched_name} <span className="text-muted">(confidence {v.confidence})</span></dd>
          <dt className="text-muted">Website</dt><dd className="break-all">{v.website}</dd>
          <dt className="text-muted">Profile</dt><dd className="break-all">{v.linkedin || "-"}</dd>
          <dt className="text-muted">Employees</dt><dd>{String(v.employee_count ?? "-")}</dd>
          <dt className="text-muted">Founded</dt><dd>{v.year_founded ?? "-"}</dd>
        </>}
      </dl>
      {v?.description && <p className="text-xs text-muted leading-relaxed border-t border-line pt-2">{v.description}</p>}
      {buyer.risk ? (
        <div className="border-t border-line pt-2">
          <p className="text-xs text-muted mb-1">Payment risk (heuristic)</p>
          <div className="flex items-center gap-2"><Badge tone={buyer.risk.band === "low" ? "good" : buyer.risk.band === "medium" ? "warn" : "bad"}>{title(buyer.risk.band)} {buyer.risk.score}/100</Badge></div>
          <ul className="list-disc pl-4 mt-1.5 text-xs text-muted space-y-0.5">{buyer.risk.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
          <p className="text-[11px] text-muted mt-1.5">{buyer.risk.method}</p>
        </div>
      ) : <p className="text-xs text-muted border-t border-line pt-2">Not investigated yet.</p>}
    </div>
  );
}

export { date };
