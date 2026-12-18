"use client";

import Link from "next/link";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useApi, type Dashboard } from "@/lib/api";
import { inr, title } from "@/lib/format";
import { Card, CardHeader, Empty, ErrorState, LinkButton, PageHeader, Skeleton, Stat } from "@/components/ui";
import { Timeline } from "@/components/domain";

const AGING_LABEL: Record<string, string> = { current: "Not due", "1_30": "1-30 d", "31_60": "31-60 d", "61_90": "61-90 d", "90_plus": "90+ d" };

export default function DashboardPage() {
  const { data, error, loading, reload } = useApi<Dashboard>("/dashboard");
  return (
    <>
      <PageHeader title="Overview" sub="Live position across receivables, recoveries and agent activity."
        actions={<><LinkButton href="/documents">Upload invoice</LinkButton><LinkButton href="/demo" variant="primary">Run autonomous demo</LinkButton></>} />
      {error && <ErrorState error={error} retry={reload} />}
      {loading && !data && <Card><Skeleton rows={6} /></Card>}
      {data && data.empty && (
        <Card><Empty title="No receivables yet" body="Upload an invoice, add one manually, or run the autonomous demo to see the full recovery workflow on a synthetic case."
          action={<div className="flex flex-wrap gap-2"><LinkButton href="/demo" variant="primary">Run autonomous demo</LinkButton><LinkButton href="/receivables">Add invoice</LinkButton></div>} /></Card>
      )}
      {data && !data.empty && (
        <div className="space-y-5">
          <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
            <Stat label="Invoiced" value={inr(data.totals.invoiced, true)} sub={`${data.counts.invoices} invoices`} />
            <Stat label="Recovered" value={inr(data.totals.recovered, true)} tone="good" sub="Confirmed payments" />
            <Stat label="Waived" value={inr(data.totals.waived ?? "0", true)} sub="Non-cash settlement reductions" />
            <Stat label="Outstanding" value={inr(data.totals.outstanding, true)} />
            <Stat label="Overdue, undisputed" value={inr(data.totals.overdue, true)} tone={Number(data.totals.overdue) > 0 ? "bad" : undefined} />
            <Stat label="Disputed" value={inr(data.totals.disputed, true)} sub={`${data.counts.pending_approvals} approval(s) waiting`} />
          </div>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <Card>
              <CardHeader title="Outstanding by ageing" sub="Principal still unpaid, by days past due" />
              <div className="min-w-0 overflow-hidden p-4 h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={Object.entries(data.aging).map(([k, v]) => ({ bucket: AGING_LABEL[k] || k, amount: Number(v) }))} margin={{ left: 8, right: 8 }}>
                    <CartesianGrid vertical={false} stroke="#e1e5df" />
                    <XAxis dataKey="bucket" tickLine={false} axisLine={false} fontSize={12} stroke="#69746c" />
                    <YAxis tickLine={false} axisLine={false} fontSize={12} stroke="#69746c" tickFormatter={(v) => (v >= 100000 ? `${v / 100000}L` : v >= 1000 ? `${v / 1000}k` : String(v))} />
                    <Tooltip formatter={(v) => inr(Number(v))} cursor={{ fill: "#f2f4ef" }} contentStyle={{ border: "1px solid #e1e5df", borderRadius: 6, fontSize: 12 }} />
                    <Bar dataKey="amount" fill="#193d32" radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
            <Card>
              <CardHeader title="Case pipeline" sub="Where each recovery case stands" />
              <ul className="divide-y divide-line">
                {Object.entries(data.cases_by_status).map(([s, n]) => (
                  <li key={s} className="flex items-center justify-between px-4 py-2.5 text-[13px]"><span>{title(s)}</span><span className="tabular-nums font-medium">{n}</span></li>
                ))}
                {!Object.keys(data.cases_by_status).length && <li><Empty title="No cases" /></li>}
              </ul>
              <div className="px-4 py-3 border-t border-line text-xs text-muted">{data.counts.blocked_actions} agent action(s) blocked by policy so far.</div>
            </Card>
          </div>
          <Card>
            <CardHeader title="Recent agent activity" action={<Link href="/activity" className="text-xs text-primary underline underline-offset-2">View all</Link>} />
            <div className="p-4"><Timeline events={data.recent_events} compact /></div>
          </Card>
        </div>
      )}
    </>
  );
}
