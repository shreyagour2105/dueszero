"use client";

import { useState } from "react";
import { useApi, type AgentEvent, type AgentInfo } from "@/lib/api";
import { Badge, Card, CardHeader, ErrorState, PageHeader, Select, Skeleton, Notice } from "@/components/ui";
import { Timeline } from "@/components/domain";
import { title } from "@/lib/format";

export default function Activity() {
  const agents = useApi<{ items: AgentInfo[]; mode: string }>("/agents");
  const [agent, setAgent] = useState("");
  const [status, setStatus] = useState("");
  const ev = useApi<{ items: AgentEvent[]; total: number }>("/events?limit=300");
  const items = (ev.data?.items || []).filter((e) => (!agent || e.agent === agent) && (!status || e.status === status));
  return (
    <>
      <PageHeader title="Agent activity" sub="Recovery decisions and tool calls, including the policy verdict for each action." />
      {agents.data && <div className="mb-4"><Notice tone="info">Execution mode: {agents.data.mode}. Agents act only through registered, policy-checked tools.</Notice></div>}
      {agents.error && <ErrorState error={agents.error} retry={agents.reload} />}
      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3 mb-5">
        {agents.data?.items.map((a) => (
          <Card key={a.name}>
            <div className="p-4">
              <div className="flex items-center justify-between"><h3 className="text-[13px] font-semibold capitalize">{a.name}</h3><span className="text-xs text-muted">{a.calls} calls</span></div>
              <div className="flex gap-1.5 mt-2"><Badge tone="good">{a.ok} ok</Badge><Badge tone="bad">{a.blocked} blocked</Badge><Badge tone="warn">{a.needs_approval} escalated</Badge>{a.errors > 0 && <Badge tone="bad">{a.errors} errors</Badge>}</div>
              <ul className="mt-3 space-y-1">{a.tools.map((t) => <li key={t.name} className="text-xs flex items-center gap-1.5"><span className="font-mono">{t.name}</span><span className="text-muted">{title(t.risk)}</span></li>)}</ul>
            </div>
          </Card>
        ))}
      </div>
      <Card>
        <CardHeader title="Timeline" sub={ev.data ? `${items.length} of ${ev.data.total} events` : undefined} action={
          <div className="flex flex-wrap gap-2">
            <div className="w-32 sm:w-40"><Select aria-label="Filter by agent" value={agent} onChange={(e) => setAgent(e.target.value)}><option value="">All agents</option>{agents.data?.items.map((a) => <option key={a.name} value={a.name}>{title(a.name)}</option>)}</Select></div>
            <div className="w-32 sm:w-40"><Select aria-label="Filter by status" value={status} onChange={(e) => setStatus(e.target.value)}><option value="">All outcomes</option><option value="ok">Ok</option><option value="blocked">Blocked</option><option value="needs_approval">Needs approval</option><option value="error">Error</option></Select></div>
          </div>} />
        <div className="p-4">{ev.loading && !ev.data ? <Skeleton /> : ev.error ? <ErrorState error={ev.error} retry={ev.reload} /> : <Timeline events={items} />}</div>
      </Card>
    </>
  );
}
