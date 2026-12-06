"use client";

import Link from "next/link";
import { useApi, type CaseSummary } from "@/lib/api";
import { inr, title } from "@/lib/format";
import { Card, Empty, ErrorState, LinkButton, PageHeader, Skeleton, StatusBadge } from "@/components/ui";

export default function Cases() {
  const { data, error, loading, reload } = useApi<{ items: CaseSummary[] }>("/cases");
  return (
    <>
      <PageHeader title="Recovery cases" sub="One case per overdue invoice. Open a case to see its plan, evidence and agent activity." />
      {error && <ErrorState error={error} retry={reload} />}
      <Card className="overflow-x-auto">
        {loading && !data && <Skeleton rows={4} />}
        {data && !data.items.length && <Empty title="No cases yet" body="Cases are opened automatically when an invoice is created." action={<LinkButton href="/demo" variant="primary">Run autonomous demo</LinkButton>} />}
        {data && data.items.length > 0 && (
          <table className="dz">
            <thead><tr><th>Case</th><th>Buyer</th><th className="num">Outstanding</th><th className="num">Overdue</th><th>Strategy</th><th>Status</th></tr></thead>
            <tbody>{data.items.map((c) => (
              <tr key={c.id}>
                <td className="font-medium"><Link className="text-primary underline underline-offset-2" href={`/cases/${c.id}`}>{c.invoice_number}</Link></td>
                <td>{c.buyer_name}</td><td className="num">{inr(c.outstanding)}</td><td className="num">{c.days_overdue ? `${c.days_overdue} d` : "-"}</td>
                <td>{c.strategy ? `${title(c.strategy)} (v${c.plan_version})` : <span className="text-muted">No plan</span>}</td><td><StatusBadge status={c.status} /></td>
              </tr>
            ))}</tbody>
          </table>
        )}
      </Card>
    </>
  );
}
