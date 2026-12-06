"use client";

import { ApprovalCard } from "@/components/approval-card";
import { Card, Empty, ErrorState, PageHeader, Skeleton } from "@/components/ui";
import { useApi, type Approval } from "@/lib/api";

export default function Approvals() {
  const { data, error, loading, reload } = useApi<{ items: Approval[] }>("/approvals");
  const pending = data?.items.filter((a) => a.status === "pending") || [];
  const done = data?.items.filter((a) => a.status !== "pending") || [];
  return (
    <>
      <PageHeader title="Approval centre" sub="Decisions the agents are not allowed to make alone. Policy escalates settlements above your auto-approval discount limit." />
      {error && <ErrorState error={error} retry={reload} />}
      {loading && !data && <Card><Skeleton /></Card>}
      {data && !data.items.length && <Card><Empty title="Nothing waiting for you" body="Out-of-policy settlements appear here for your decision." /></Card>}
      <div className="space-y-4">
        {pending.length > 0 && <h2 className="text-[13px] font-semibold">Pending ({pending.length})</h2>}
        {pending.map((a) => <ApprovalCard key={a.id} a={a} onDone={reload} />)}
        {done.length > 0 && <h2 className="text-[13px] font-semibold pt-2">Decided</h2>}
        {done.map((a) => <ApprovalCard key={a.id} a={a} onDone={reload} />)}
      </div>
    </>
  );
}
