"use client";

import { useState } from "react";
import { useApi, type Buyer } from "@/lib/api";
import { Badge, Card, Empty, ErrorState, PageHeader, Skeleton, StatusBadge } from "@/components/ui";
import { BuyerCard } from "@/components/domain";
import { title } from "@/lib/format";

export default function Buyers() {
  const { data, error, loading, reload } = useApi<{ items: Buyer[] }>("/buyers");
  const [sel, setSel] = useState<string>("");
  const cur = data?.items.find((b) => b.id === sel) || data?.items[0];
  return (
    <>
      <PageHeader title="Buyer intelligence" sub="Company verification from Crustdata and public evidence from Olostep. Fields that could not be retrieved are shown as unavailable, never guessed." />
      {error && <ErrorState error={error} retry={reload} />}
      {loading && !data && <Card><Skeleton /></Card>}
      {data && !data.items.length && <Card><Empty title="No buyers yet" body="Buyers are created with their first invoice. Investigate a case to enrich the buyer." /></Card>}
      {data && data.items.length > 0 && (
        <div className="grid grid-cols-1 lg:grid-cols-[1fr_380px] gap-5 items-start">
          <Card className="overflow-x-auto">
            <table className="dz"><thead><tr><th>Buyer</th><th>Domain</th><th>Verification</th><th>Risk</th></tr></thead>
              <tbody>{data.items.map((b) => (
                <tr key={b.id} onClick={() => setSel(b.id)} className="cursor-pointer" aria-selected={cur?.id === b.id}>
                  <td className="font-medium"><button className="text-left underline-offset-2 hover:underline" onClick={() => setSel(b.id)}>{b.name}</button></td><td>{b.domain || "-"}</td>
                  <td><StatusBadge status={b.verification?.status || "unverified"} /></td>
                  <td>{b.risk ? <Badge tone={b.risk.band === "low" ? "good" : b.risk.band === "medium" ? "warn" : "bad"}>{title(b.risk.band)}</Badge> : <span className="text-muted">-</span>}</td>
                </tr>))}</tbody></table>
          </Card>
          {cur && <Card><div className="p-4"><BuyerCard buyer={cur} /></div></Card>}
        </div>
      )}
    </>
  );
}
