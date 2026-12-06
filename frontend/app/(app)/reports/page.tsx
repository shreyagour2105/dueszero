"use client";

import { Download, FileText } from "lucide-react";
import { useState } from "react";
import { api, ApiError, downloadFile, useApi, type CaseSummary, type ReportRec } from "@/lib/api";
import { time } from "@/lib/format";
import { Button, Card, CardHeader, Empty, ErrorState, Notice, PageHeader, Select, Skeleton } from "@/components/ui";

export default function ReportsPage() {
  const reports = useApi<{ items: ReportRec[] }>("/reports");
  const cases = useApi<{ items: CaseSummary[] }>("/cases");
  const [caseId, setCaseId] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [preview, setPreview] = useState<Record<string, unknown> | null>(null);

  async function generate() {
    const target = caseId || cases.data?.items[0]?.id;
    if (!target) return;
    setBusy(true); setErr("");
    try {
      await api.post(`/cases/${target}/reports`);
      reports.reload();
    } catch (e) { setErr((e as ApiError).message); }
    finally { setBusy(false); }
  }

  async function inspect(id: string) {
    setErr("");
    try { setPreview(await api.get<Record<string, unknown>>(`/reports/${id}/data`)); }
    catch (e) { setErr((e as ApiError).message); }
  }

  return (
    <>
      <PageHeader title="Reports" sub="Downloadable PDF recovery evidence packages assembled strictly from persisted case state, payments, verification, security events and audit timeline."
        actions={cases.data && cases.data.items.length > 0 ? (
          <div className="flex flex-wrap items-center gap-2">
            <div className="w-44 sm:w-64"><Select aria-label="Case for report" value={caseId || cases.data.items[0]?.id} onChange={(e) => setCaseId(e.target.value)}>
              {cases.data.items.map((c) => <option key={c.id} value={c.id}>{c.title}</option>)}
            </Select></div>
            <Button variant="primary" loading={busy} onClick={generate}><FileText className="size-3.5" aria-hidden />Generate report</Button>
          </div>
        ) : undefined} />
      {err && <div className="mb-4"><Notice tone="bad">{err}</Notice></div>}
      {reports.error && <ErrorState error={reports.error} retry={reports.reload} />}

      <Card className="overflow-x-auto">
        <CardHeader title="Generated evidence reports" />
        {reports.loading && !reports.data && <Skeleton rows={4} />}
        {reports.data && !reports.data.items.length && <Empty title="No reports generated yet" body="Generate an evidence report from a recovery case or the autonomous demo." />}
        {reports.data && reports.data.items.length > 0 && (
          <table className="dz">
            <thead><tr><th>Case</th><th>Generated</th><th className="num">Size</th><th>SHA-256</th><th></th></tr></thead>
            <tbody>{reports.data.items.map((r) => (
              <tr key={r.id}>
                <td className="font-medium">{r.title}</td>
                <td>{time(r.created_at)}</td>
                <td className="num">{(r.bytes / 1024).toFixed(1)} KB</td>
                <td className="font-mono text-xs">{r.sha256.slice(0, 16)}…</td>
                <td className="text-right space-x-2 whitespace-nowrap">
                  <Button size="sm" variant="ghost" onClick={() => inspect(r.id)}>Inspect JSON</Button>
                  <Button size="sm" onClick={() => {
                    setErr("");
                    void downloadFile(`/reports/${r.id}/download`, `dueszero-evidence-${r.case_id}.pdf`)
                      .catch((error: Error) => setErr(error.message));
                  }}><Download className="size-3" aria-hidden />PDF</Button>
                </td>
              </tr>
            ))}</tbody>
          </table>
        )}
      </Card>

      {preview && (
        <Card className="mt-5">
          <CardHeader title="Report payload" action={<Button size="sm" variant="ghost" onClick={() => setPreview(null)}>Close</Button>} />
          <pre className="p-4 text-[11px] font-mono overflow-auto max-h-96 bg-bg">{JSON.stringify(preview, null, 2)}</pre>
        </Card>
      )}
    </>
  );
}
