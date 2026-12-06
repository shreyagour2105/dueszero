"use client";

import { useState } from "react";
import { useApi, type CaseSummary, type Graph } from "@/lib/api";
import { Card, CardHeader, Empty, ErrorState, LinkButton, PageHeader, Select, Skeleton } from "@/components/ui";
import { EvidenceGraph } from "@/components/domain";

export default function Evidence() {
  const cases = useApi<{ items: CaseSummary[] }>("/cases");
  const [selectedId, setId] = useState("");
  const id = selectedId || cases.data?.items[0]?.id || "";
  const g = useApi<Graph>(id ? `/cases/${id}/graph` : null);
  return (
    <>
      <PageHeader title="Evidence graph" sub="Every fact in a case, linked to its source: documents, payments, buyer verification, public evidence and communications." />
      {cases.loading && <Card><Skeleton /></Card>}
      {cases.error && <ErrorState error={cases.error} retry={cases.reload} />}
      {cases.data && !cases.data.items.length && <Card><Empty title="No cases yet" body="Evidence is collected as a case progresses." action={<LinkButton href="/demo" variant="primary">Run autonomous demo</LinkButton>} /></Card>}
      {cases.data && cases.data.items.length > 0 && (
        <Card>
          <CardHeader title="Case" action={<div className="w-40 sm:w-72"><Select aria-label="Select case" value={id} onChange={(e) => setId(e.target.value)}>{cases.data.items.map((c) => <option key={c.id} value={c.id}>{c.title}</option>)}</Select></div>} />
          <div className="p-4">{g.loading && !g.data ? <Skeleton /> : g.error ? <ErrorState error={g.error} retry={g.reload} /> : g.data && <EvidenceGraph graph={g.data} />}</div>
        </Card>
      )}
    </>
  );
}
