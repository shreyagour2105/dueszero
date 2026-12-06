"use client";

import { CheckCircle2, CircleAlert, Download } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { runRecoveryJob, downloadFile, type DemoResult } from "@/lib/api";
import { Button, Card, CardHeader, Field, Input, Notice, PageHeader, LinkButton } from "@/components/ui";

export default function DemoPage() {
  const [domain, setDomain] = useState("razorpay.com");
  const [phase, setPhase] = useState("");
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState<DemoResult | null>(null);
  const [err, setErr] = useState("");
  const [dErr, setDErr] = useState("");

  async function run() {
    setErr(""); setDErr("");
    const d = domain.trim().toLowerCase();
    if (d && !/^[a-z0-9.-]+\.[a-z]{2,}$/.test(d)) { setDErr("Enter a domain like example.com, or leave blank."); return; }
    setBusy(true); setPhase("Submitting recovery"); setRes(null);
    try { setRes(await runRecoveryJob<DemoResult>("/demo/run", { buyer_domain: d }, setPhase)); }
    catch (e) { setErr((e as Error).message); }
    finally { setBusy(false); }
  }

  return (
    <>
      <PageHeader title="Autonomous recovery demo" sub="Runs the whole workflow on a synthetic ₹1,20,000 invoice through the real agents, tools and policy engine. Every step below is computed, then verified against stored state." />
      <div className="grid grid-cols-1 lg:grid-cols-[320px_1fr] gap-5 items-start">
        <Card>
          <CardHeader title="Scenario" />
          <div className="p-4 space-y-4">
            <Field label="Buyer domain for live verification" hint="Crustdata looks this real domain up. The invoice, dispute and amounts are synthetic." error={dErr}>
              {(id) => <Input id={id} value={domain} onChange={(e) => setDomain(e.target.value)} placeholder="example.com" />}
            </Field>
            <Button variant="primary" loading={busy} onClick={run} className="w-full h-9">{busy ? phase : "Run autonomous recovery"}</Button>
            {err && <Notice tone="bad">{err}</Notice>}
            <ol className="text-xs text-muted list-decimal pl-4 space-y-1">
              <li>Upload invoice of ₹1,20,000</li><li>Reconcile ₹35,000 partial payment</li><li>Reject a malicious document</li><li>Investigate the buyer</li>
              <li>Plan, then send an authorised reminder</li><li>Process a buyer dispute and adapt the plan</li><li>Escalate a 30% settlement for approval</li><li>Generate the evidence report</li>
            </ol>
          </div>
        </Card>
        <Card>
          <CardHeader title="Execution" sub={res ? (res.verified ? "All checks passed against stored state" : "One or more checks failed") : undefined} />
          {!res && !busy && <p className="p-6 text-[13px] text-muted">Results appear here after a run.</p>}
          {busy && <p className="p-6 text-[13px] text-muted" aria-live="polite">Running steps against the live API. This can take several seconds while integrations respond.</p>}
          {res && (
            <>
              <ol className="divide-y divide-line">
                {res.steps.map((s) => (
                  <li key={s.step} className="flex gap-3 px-4 py-3">
                    {s.ok ? <CheckCircle2 className="size-4 mt-0.5 text-primary shrink-0" aria-label="Passed" /> : <CircleAlert className="size-4 mt-0.5 text-danger shrink-0" aria-label="Failed" />}
                    <div><p className="text-[13px] font-medium">{s.step}. {s.name}</p><p className="text-xs text-muted">{s.summary}</p></div>
                  </li>
                ))}
              </ol>
              <div className="flex flex-wrap gap-2 p-4 border-t border-line">
                <LinkButton href={`/cases/${res.case_id}`} variant="primary">Open case workspace</LinkButton>
                <LinkButton href="/approvals" variant="accent">Review pending approval</LinkButton>
                <Button onClick={() => downloadFile(`/reports/${res.report_id}/download`, "dueszero-evidence-report.pdf")}><Download className="size-3.5" aria-hidden />Download evidence report</Button>
              </div>
            </>
          )}
        </Card>
      </div>
      <p className="text-xs text-muted mt-4">Integration results depend on configured keys. <Link href="/settings" className="underline underline-offset-2">See integration status</Link>.</p>
    </>
  );
}
