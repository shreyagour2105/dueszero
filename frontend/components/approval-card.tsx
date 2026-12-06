"use client";

import { useState } from "react";
import Link from "next/link";
import { api, ApiError, type Approval } from "@/lib/api";
import { date, inr, time } from "@/lib/format";
import { Badge, Button, Card, Notice, StatusBadge, Textarea } from "@/components/ui";

export function ApprovalCard({ a, onDone }: { a: Approval; onDone: () => void }) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState("");
  const [err, setErr] = useState("");
  async function decide(decision: "approve" | "reject") {
    setBusy(decision); setErr("");
    try { await api.post(`/approvals/${a.id}/decision`, { decision, note }); onDone(); }
    catch (e) { setErr((e as ApiError).message); } finally { setBusy(""); }
  }
  return (
    <Card>
      <div className="p-4 space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-[14px] font-semibold">{a.title}</h3><StatusBadge status={a.status} /><Badge tone="bad">High risk</Badge>
          <span className="text-xs text-muted ml-auto">{time(a.created_at)}</span>
        </div>
        <p className="text-[13px] text-ink/90">{a.summary}</p>
        <dl className="grid grid-cols-3 gap-3 text-[13px] border border-line rounded-md p-3 bg-bg">
          <div><dt className="text-xs text-muted">Outstanding</dt><dd className="font-medium tabular-nums">{inr(a.proposal.outstanding)}</dd></div>
          <div><dt className="text-xs text-muted">Buyer offers</dt><dd className="font-medium tabular-nums">{inr(a.proposal.offer)}</dd></div>
          <div><dt className="text-xs text-muted">Discount</dt><dd className="font-medium tabular-nums">{a.proposal.discount_pct.toFixed(1)}%</dd></div>
        </dl>
        {a.proposal.installments && (
          <ul className="text-[13px] space-y-1" aria-label="Proposed installments">
            {a.proposal.installments.map((item) => <li key={item.due_date}>{date(item.due_date)} · {inr(item.amount)}</li>)}
          </ul>
        )}
        <p className="text-xs text-muted">Agent recommendation: <span className="text-ink font-medium">{a.recommended === "counter" ? "Counter-offer; this discount is steep" : "Approve"}</span>. This is a recommendation only; the decision is yours.</p>
        {a.status === "pending" ? (
          <div className="space-y-2">
            <Textarea aria-label="Decision note" placeholder="Optional note for the audit trail" value={note} onChange={(e) => setNote(e.target.value)} className="min-h-14" maxLength={400} />
            {err && <Notice tone="bad">{err}</Notice>}
            <div className="flex gap-2">
              <Button variant="primary" loading={busy === "approve"} onClick={() => decide("approve")}>Approve settlement</Button>
              <Button variant="danger" loading={busy === "reject"} onClick={() => decide("reject")}>Reject</Button>
              <Link href={`/cases/${a.case_id}`} className="ml-auto text-xs text-muted underline underline-offset-2 self-center">Open case</Link>
            </div>
          </div>
        ) : <p className="text-xs text-muted">Decided by {a.decided_by} {a.note ? `· "${a.note}"` : ""}</p>}
      </div>
    </Card>
  );
}
