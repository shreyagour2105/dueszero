"use client";

import { CheckCircle2, CircleAlert, Download } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { useRecoveryJob, downloadFile, type DemoResult } from "@/lib/api";
import { Button, Card, CardHeader, Field, Input, Notice, PageHeader, LinkButton, Select } from "@/components/ui";

export default function DemoPage() {
  const [domain, setDomain] = useState("");
  const [mode, setMode] = useState<"synthetic" | "live">("synthetic");
  const [dErr, setDErr] = useState("");
  const recovery = useRecoveryJob<DemoResult>("/demo/run");
  const res = recovery.job?.result;

  function run() {
    setDErr("");
    const d = domain.trim().toLowerCase();
    if (mode === "live" && d && !/^[a-z0-9.-]+\.[a-z]{2,}$/.test(d)) {
      setDErr("Enter a domain like example.com, or leave blank.");
      return;
    }
    void recovery.start({ mode, buyer_domain: mode === "live" ? d : "" });
  }

  return (
    <>
      <PageHeader title="Autonomous recovery demo" sub="Runs the whole workflow on a synthetic ₹1,20,000 invoice through the real agents, tools and policy engine. Every step below is computed, then verified against stored state." />
      <div className="grid grid-cols-1 lg:grid-cols-[320px_1fr] gap-5 items-start">
        <Card>
          <CardHeader title="Scenario" />
          <div className="p-4 space-y-4">
            <Field label="Execution mode">
              {(id) => <Select id={id} value={mode} disabled={recovery.busy}
                onChange={(e) => { setMode(e.target.value === "live" ? "live" : "synthetic"); setDErr(""); }}>
                <option value="synthetic">Deterministic synthetic demo</option>
                <option value="live">Live AI + providers</option>
              </Select>}
            </Field>
            {mode === "live" && <Field label="Buyer domain for live verification" error={dErr}>
              {(id) => <Input id={id} value={domain} onChange={(e) => setDomain(e.target.value)} placeholder="example.com" />}
            </Field>}
            <Button variant="primary" loading={recovery.busy} disabled={!recovery.ready}
              onClick={recovery.canReconnect ? recovery.reconnect : run} className="w-full h-9">
              {recovery.canReconnect ? "Reconnect to demo" : "Run autonomous recovery"}
            </Button>
            {recovery.error && <Notice tone="bad">{recovery.error}</Notice>}
            <ol className="text-xs text-muted list-decimal pl-4 space-y-1">
              <li>Upload invoice of ₹1,20,000</li><li>Reconcile ₹35,000 partial payment</li><li>Reject a malicious document</li><li>Investigate the buyer</li>
              <li>Plan and evaluate a simulated reminder</li><li>Process a buyer dispute and adapt the plan</li><li>Escalate a 30% settlement for approval</li><li>Generate the evidence report</li>
            </ol>
          </div>
        </Card>
        <Card>
          <CardHeader title="Execution" sub={res ? (res.verified ? "All checks passed against stored state" : "One or more checks failed") : undefined} />
          {!res && !recovery.status && !recovery.busy && <p className="p-6 text-[13px] text-muted">Results appear here after a run.</p>}
          {recovery.status && <p className="px-4 py-3 text-[13px] text-muted" aria-live="polite">{recovery.status}</p>}
          {res && (
            <>
              {res.mode && <p className="px-4 pb-3 text-xs text-muted">{res.mode === "synthetic" ? "Deterministic synthetic demo" : `Live-provider demo · ${res.supervisor_mode === "llm_supervised" ? "LLM supervised" : "AI not verified (rules/fallback)"}`}</p>}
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
                {res.awaiting_approval && <LinkButton href="/approvals" variant="accent">Review pending approval</LinkButton>}
                <Button onClick={() => downloadFile(`/reports/${res.report_id}/download`, "dueszero-evidence-report.pdf")}><Download className="size-3.5" aria-hidden />Download evidence report</Button>
              </div>
            </>
          )}
        </Card>
      </div>
      <p className="text-xs text-muted mt-4">The live demo executes configured AI and buyer verification. Outreach is simulated for every demo. <Link href="/settings" className="underline underline-offset-2">See integration status</Link>.</p>
    </>
  );
}
