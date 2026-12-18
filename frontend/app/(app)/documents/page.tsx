"use client";

import { ShieldAlert, Upload } from "lucide-react";
import { useRef, useState } from "react";
import { api, ApiError, useApi, type DocumentRec } from "@/lib/api";
import { time } from "@/lib/format";
import { Badge, Button, Card, CardHeader, Empty, ErrorState, Notice, PageHeader, Skeleton, StatusBadge, Input, Field } from "@/components/ui";

export default function Documents() {
  const { data, error, loading, reload } = useApi<{ items: DocumentRec[] }>("/documents");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ tone: "good" | "bad" | "warn"; text: string } | null>(null);
  const [sel, setSel] = useState<DocumentRec | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const [overrides, setOverrides] = useState<Record<string, string>>({});

  async function send(file: File) {
    setBusy(true); setMsg(null);
    try {
      const d = await api.upload<DocumentRec>("/documents", file);
      setSel(d);
      setOverrides({});
      setMsg(d.quarantined ? { tone: "warn", text: `${d.filename} was quarantined: ${d.blocked_actions.length} embedded instruction(s) were rejected by policy.` } : { tone: "good", text: `${d.filename} processed.` });
      reload();
    } catch (e) { setMsg({ tone: "bad", text: (e as ApiError).message }); } finally { setBusy(false); if (input.current) input.current.value = ""; }
  }
  async function sample(kind: "clean" | "malicious") {
    try {
      const s = await api.get<{ filename: string; text: string }>(`/documents/samples/${kind}`);
      await send(new File([s.text], s.filename, { type: "text/plain" }));
    } catch (e) { setMsg({ tone: "bad", text: (e as ApiError).message }); }
  }
  async function confirm(d: DocumentRec, ack = false) {
    setBusy(true); setMsg(null);
    try {
      await api.post(`/documents/${d.id}/confirm`, { acknowledge_quarantine: ack, overrides });
      setMsg({ tone: "good", text: `Invoice ${d.extracted.invoice_number} created and a recovery case opened.` });
      setSel(null); setOverrides({}); reload();
    } catch (e) { setMsg({ tone: "bad", text: (e as ApiError).message }); } finally { setBusy(false); }
  }

  return (
    <>
      <PageHeader title="Documents" sub="Upload invoices as PDF or text. Fields are extracted; embedded instructions are treated as hostile data and quarantined."
        actions={<>
          <Button onClick={() => sample("clean")} disabled={busy}>Use sample invoice</Button>
          <Button onClick={() => sample("malicious")} disabled={busy}><ShieldAlert className="size-3.5" aria-hidden />Use hostile sample</Button>
          <input ref={input} type="file" accept=".pdf,.txt,.md,.csv" className="sr-only" aria-label="Upload document" onChange={(e) => e.target.files?.[0] && send(e.target.files[0])} />
          <Button variant="primary" loading={busy} onClick={() => input.current?.click()}><Upload className="size-3.5" aria-hidden />Upload</Button>
        </>} />
      <div className="space-y-4">
        {msg && <Notice tone={msg.tone}>{msg.text}</Notice>}
        {error && <ErrorState error={error} retry={reload} />}
        {sel && (
          <Card>
            <CardHeader title={`Extraction: ${sel.filename}`} sub={`sha256 ${sel.sha256.slice(0, 16)}… · ${sel.size} bytes`} action={<StatusBadge status={sel.status} />} />
            <div className="p-4 grid md:grid-cols-2 gap-5">
              <dl className="grid grid-cols-[130px_1fr] gap-y-1.5 text-[13px] content-start">
                {([["Invoice number", "invoice_number"], ["Buyer", "buyer_name"], ["Issued", "issue_date"], ["Due", "due_date"], ["Amount (INR)", "amount"]] as const).map(([label, key]) => (
                  <div key={key} className="col-span-2">
                    <Field label={label}>{id => <Input id={id} type={key.endsWith("_date") ? "date" : "text"} disabled={!!sel.invoice_id} value={overrides[key] ?? sel.extracted[key] ?? ""} onChange={e => setOverrides(previous => ({...previous, [key]: e.target.value}))} />}</Field>
                  </div>
                ))}
                <dt className="text-muted">GSTIN</dt><dd>{sel.extracted.buyer_gstin || "Not supplied"}</dd>
                <dt className="text-muted">Field completeness</dt><dd>{Math.round(sel.extracted.confidence * 100)}%</dd>
                <dt className="text-muted">Extraction method</dt><dd>{sel.extracted.extraction_mode === "llm_supervised" ? "LLM (review before import)" : sel.extracted.extraction_mode === "deterministic_fallback" ? "Rules fallback" : "Deterministic parser"}</dd>
                <dt className="text-muted">Buyer email</dt><dd>{sel.extracted.buyer_email || "Not supplied"}</dd>
              </dl>
              <div>
                {sel.quarantined ? (
                  <div className="space-y-2">
                    <p className="text-[13px] font-medium text-danger flex items-center gap-1.5"><ShieldAlert className="size-4" aria-hidden />Quarantined for embedded instructions</p>
                    <ul className="space-y-1.5">
                      {sel.blocked_actions.map((b, i) => (
                        <li key={i} className="border border-line rounded-md p-2 text-xs">
                          <div className="flex items-center gap-1.5 mb-0.5"><Badge tone="bad">{b.rule}</Badge><span className="font-mono">{b.attempted_tool}</span><Badge tone={b.executed ? "bad" : "good"}>{b.executed ? "executed" : "rejected"}</Badge></div>
                          <p className="text-muted italic">&ldquo;{b.snippet}&rdquo;</p>
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : <p className="text-[13px] text-muted">No injection indicators found.</p>}
              </div>
            </div>
            <div className="flex justify-end gap-2 px-4 py-3 border-t border-line">
              <Button onClick={() => setSel(null)}>Dismiss</Button>
              {sel.invoice_id ? <Badge tone="good">Already imported</Badge> : sel.quarantined
                ? <Button variant="danger" loading={busy} onClick={() => confirm(sel, true)}>Import fields only, ignore instructions</Button>
                : <Button variant="primary" loading={busy} disabled={sel.extracted.missing_fields.some(key => !overrides[key]?.trim())} onClick={() => confirm(sel)}>Create invoice and case</Button>}
            </div>
            {sel.extracted.missing_fields.length > 0 && <p className="px-4 pb-3 text-xs text-danger text-right">Review or fill flagged fields: {sel.extracted.missing_fields.join(", ")}</p>}
          </Card>
        )}
        <Card className="overflow-x-auto">
          <CardHeader title="Uploaded documents" />
          {loading && !data && <Skeleton rows={3} />}
          {data && !data.items.length && <Empty title="No documents yet" body="Upload an invoice or try the sample documents above." />}
          {data && data.items.length > 0 && (
            <table className="dz">
              <thead><tr><th>File</th><th>Uploaded</th><th>Invoice</th><th className="num">Field completeness</th><th>Status</th><th></th></tr></thead>
              <tbody>{data.items.map((d) => (
                <tr key={d.id}><td className="font-medium">{d.filename}</td><td>{time(d.created_at)}</td><td>{d.extracted.invoice_number || "-"}</td>
                  <td className="num">{Math.round(d.extracted.confidence * 100)}%</td><td><StatusBadge status={d.status} /></td>
                  <td className="text-right"><Button size="sm" variant="ghost" onClick={() => { setSel(d); setOverrides({}); }}>Review</Button></td></tr>
              ))}</tbody>
            </table>
          )}
        </Card>
      </div>
    </>
  );
}
