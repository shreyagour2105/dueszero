"use client";

import { Download } from "lucide-react";
import { use, useEffect, useState } from "react";
import { api, useRecoveryJob, ApiError, downloadFile, useApi, type CaseDetail, type Graph, type Installment } from "@/lib/api";
import { date, inr } from "@/lib/format";
import { Button, Card, Empty, ErrorState, Field, Input, Modal, Notice, PageHeader, Skeleton, StatusBadge, Tabs, Textarea } from "@/components/ui";
import { BuyerCard, EvidenceGraph, MessageThread, PlanView, Timeline } from "@/components/domain";
import { ApprovalCard } from "@/components/approval-card";

export default function CaseWorkspace({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return <CaseWorkspaceContent key={id} id={id} />;
}

type RecoveryResult = { reminder: { status: string; rule?: string; delivery?: string } | null; mode: string; in_progress?: boolean };

function recoveryOutcome(result: RecoveryResult) {
  if (result.in_progress) return "A recovery review is already running.";
  const reminder = result.reminder;
  const modes: Record<string, string> = {
    llm_supervised: "LLM supervised", deterministic: "Deterministic", deterministic_fallback: "Deterministic fallback",
  };
  const outcomes: Record<string, string> = {
    simulated: "Reminder recorded on the simulated channel.",
    accepted: "Reminder accepted by email provider; inbox delivery not verified.",
    failed: reminder?.delivery ?? "Provider rejected the reminder.",
    unknown: "Delivery outcome uncertain; check provider before retrying.",
    queued: "Reminder queued for delivery.",
    case_on_hold: "The case is closed or waiting on a decision.",
    not_overdue: "The invoice is current.",
    already_sent: "An initial reminder is already on record.",
    blocked: `Reminder blocked by policy (${reminder?.rule ?? "unknown rule"}).`,
  };
  return `Recovery review complete (${modes[result.mode]}). ${reminder ? outcomes[reminder.status] ?? "" : ""}`;
}

function CaseWorkspaceContent({ id }: { id: string }) {
  const { data, error, loading, reload } = useApi<CaseDetail>(`/cases/${id}`);
  const graph = useApi<Graph>(`/cases/${id}/graph`);
  const [tab, setTab] = useState("plan");
  const recovery = useRecoveryJob<RecoveryResult>(`/cases/${id}/run`);
  const recoveryResult = recovery.job?.result;
  const reloadGraph = graph.reload;
  useEffect(() => {
    if (recoveryResult) { void reload(); void reloadGraph(); }
  }, [recoveryResult, reload, reloadGraph]);
  const [busy, setBusy] = useState("");
  const [note, setNote] = useState<{ tone: "good" | "bad" | "warn"; text: string } | null>(null);
  const [reply, setReply] = useState("");
  const [showSchedule, setShowSchedule] = useState(false);
  const [installments, setInstallments] = useState<Installment[]>([
    { due_date: "", amount: "" }, { due_date: "", amount: "" },
  ]);

  function updateInstallment(index: number, field: keyof Installment, value: string) {
    setInstallments((rows) => rows.map((row, position) => position === index ? { ...row, [field]: value } : row));
  }

  async function act(key: string, fn: () => Promise<string>) {
    setBusy(key); setNote(null);
    try { setNote({ tone: "good", text: await fn() }); }
    catch (e) { const er = e as ApiError; setNote({ tone: er.status === 403 ? "warn" : "bad", text: er.rule ? `${er.message} (policy rule: ${er.rule})` : er.message }); }
    finally { setBusy(""); reload(); graph.reload(); }
  }

  if (error) return <ErrorState error={error} retry={reload} />;
  if (loading && !data) return <Card><Skeleton rows={8} /></Card>;
  if (!data) return null;
  const { case: c, invoice: inv, buyer } = data;
  const pending = data.approvals.filter((a) => a.status === "pending");

  return (
    <>
      <PageHeader title={c.title} sub={`Invoice ${inv.invoice_number} · due ${date(inv.due_date)} · ${inv.days_overdue} days overdue`}
        actions={<>
          <StatusBadge status={c.status} />
          <Button variant="primary" disabled={!!busy || !recovery.ready} loading={recovery.busy}
            onClick={recovery.canReconnect ? recovery.reconnect : () => { setNote(null); void recovery.start(); }}>
            {recovery.canReconnect ? "Reconnect to recovery" : "Run recovery"}
          </Button>
          <Button loading={busy === "inv"} onClick={() => act("inv", async () => { const r = await api.post<{ risk: { band: string } }>(`/cases/${id}/investigate`); return `Investigation complete. Buyer risk: ${r.risk.band}.`; })}>Investigate buyer</Button>
          <Button loading={busy === "plan"} onClick={() => act("plan", async () => { await api.post(`/cases/${id}/plan`); return "Recovery plan updated."; })}>Re-plan</Button>
          <Button loading={busy === "rem"} onClick={() => act("rem", async () => { const result = await api.post<{ delivery: string }>(`/cases/${id}/reminders`, { tone: inv.days_overdue > 45 ? "firm" : "courteous" }); return result.delivery; })}>Send reminder</Button>
          <Button variant="primary" loading={busy === "rep"} onClick={() => act("rep", async () => { const r = await api.post<{ id: string }>(`/cases/${id}/reports`); await downloadFile(`/reports/${r.id}/download`, `dueszero-evidence-${id}.pdf`); return "Evidence report generated and downloaded."; })}><Download className="size-3.5" aria-hidden />Evidence report</Button>
        </>} />
      {recovery.status && <p className="mb-2 text-[13px] text-muted" aria-live="polite">{recovery.status}</p>}
      {recovery.error && <div className="mb-4"><Notice tone="bad">{recovery.error}</Notice></div>}
      {recoveryResult && <div className="mb-4"><Notice tone="good">{recoveryOutcome(recoveryResult)}</Notice></div>}
      {note && <div className="mb-4"><Notice tone={note.tone}>{note.text}</Notice></div>}
      {pending.length > 0 && <div className="mb-4"><Notice tone="warn">{pending.length} decision(s) need your approval. Open the Approvals tab.</Notice></div>}

      <div className="grid grid-cols-2 lg:grid-cols-6 gap-3 mb-5">
        {[["Invoice amount", inr(inv.amount)], ["Received", inr(inv.paid_amount)], ["Waived", inr(inv.waived_amount ?? "0")], ["Outstanding", inr(inv.outstanding)], ["Statutory interest", inr(data.interest.interest)], ["Plan version", `v${c.plan_version}`]].map(([k, v]) => (
          <div key={k} className="bg-surface border border-line rounded-lg px-4 py-3"><p className="text-xs text-muted">{k}</p><p className="text-[18px] font-semibold tabular-nums mt-0.5">{v}</p></div>
        ))}
      </div>
      {c.settlement && <div className="mb-4"><Notice tone="good">Settlement agreed: {inr(c.settlement.amount)} ({c.settlement.discount_pct.toFixed(1)}% discount), {c.settlement.auto_approved ? "within policy" : `approved by ${c.settlement.approved_by}`}.{inv.settlement_remaining !== undefined && <> Settlement payment remaining: {inr(inv.settlement_remaining)}. The agreed waiver is posted once the settlement is fully paid.</>}</Notice></div>}

      {c.status === "settlement_agreed" && c.settlement && inv.settlement_remaining === undefined &&
        <div className="mb-4"><Notice tone="warn">This older agreement needs reconciliation against its original approval and confirmed bank payments.</Notice>
          <Button loading={busy === "legacy"} onClick={() => act("legacy", async () => { await api.post(`/cases/${id}/settlement/reconcile-legacy`); return "Historical settlement reconciled."; })}>Reconcile legacy settlement</Button></div>}
      {c.settlement?.installments && (
        <ul className="mb-4 text-[13px] space-y-1" aria-label="Agreed installments">
          {c.settlement.installments.map((item) => <li key={item.due_date}>{date(item.due_date)} · {inr(item.amount)}</li>)}
        </ul>
      )}

      <Tabs value={tab} onChange={setTab} tabs={[
        { id: "plan", label: "Recovery plan" }, { id: "graph", label: "Evidence graph", count: graph.data?.nodes.length }, { id: "timeline", label: "Agent timeline", count: data.events.length },
        { id: "messages", label: "Communications", count: data.messages.length }, { id: "buyer", label: "Buyer intelligence" }, { id: "approvals", label: "Approvals", count: data.approvals.length },
      ]} />

      {tab === "plan" && <Card><div className="p-4"><PlanView plan={c.plan} version={c.plan_version} reason={c.plan_reason} />
        {c.plan_history && c.plan_history.length > 0 && <div className="mt-4 text-xs text-muted"><p className="font-medium text-ink mb-1">Plan history</p>{c.plan_history.map((h) => <p key={h.version}>v{h.version} replaced: {h.replaced_because}</p>)}</div>}
        {data.payments.length > 0 && <div className="mt-4"><p className="text-xs font-medium mb-1">Payments received</p><ul className="text-[13px]">{data.payments.map((p) => <li key={p.id}>{date(p.payment_date)} · {inr(p.amount)} · <span className="font-mono text-xs">{p.reference}</span></li>)}</ul></div>}
      </div></Card>}
      {tab === "graph" && <Card><div className="p-4">{graph.data ? <EvidenceGraph graph={graph.data} /> : <Skeleton />}</div></Card>}
      {tab === "timeline" && <Card><div className="p-4"><Timeline events={[...data.events].reverse()} /></div></Card>}
      {tab === "messages" && (
        <Card><div className="p-4 space-y-4">
          <MessageThread messages={data.messages} />
          {Number(inv.outstanding) > 0 && c.status !== "settlement_agreed" && (
            <Button onClick={() => { setNote(null); setShowSchedule(true); }}>Propose payment plan</Button>
          )}
          <div className="border-t border-line pt-4 space-y-2">
            <label htmlFor="reply" className="text-xs font-medium">Simulate a buyer reply</label>
            <Textarea id="reply" value={reply} onChange={(e) => setReply(e.target.value)} placeholder="e.g. 20 units arrived damaged, so we dispute this invoice." maxLength={5000} />
            <Button variant="primary" disabled={!reply.trim()} loading={busy === "msg"} onClick={() => act("msg", async () => {
              const r = await api.post<{ actions: string[] }>(`/cases/${id}/buyer-messages`, { text: reply }); setReply("");
              return `Reply processed. ${r.actions.length ? "Agent actions: " + r.actions.join(", ").replaceAll("_", " ") + "." : "No further action needed."}`; })}>Process reply</Button>
          </div>
        </div></Card>
      )}
      {tab === "buyer" && <Card><div className="p-4 max-w-xl"><BuyerCard buyer={buyer} /></div></Card>}
      <Modal open={showSchedule} onClose={() => setShowSchedule(false)} title="Propose payment plan">
        <form className="space-y-3" onSubmit={(event) => {
          event.preventDefault();
          void act("schedule", async () => {
            await api.post(`/cases/${id}/settlements`, { installments });
            setShowSchedule(false);
            setTab("approvals");
            return "Payment plan submitted for owner approval.";
          });
        }}>
          {note?.tone === "bad" && <Notice tone="bad">{note.text}</Notice>}
          {installments.map((row, index) => (
            <div key={index} className="grid grid-cols-2 gap-2">
              <Field label={`Installment ${index + 1} due date`}>{(fieldId) => (
                <Input id={fieldId} type="date" required value={row.due_date} onChange={(event) => updateInstallment(index, "due_date", event.target.value)} />
              )}</Field>
              <Field label={`Installment ${index + 1} amount (INR)`}>{(fieldId) => (
                <Input id={fieldId} type="number" min="0.01" step="0.01" required value={row.amount} onChange={(event) => updateInstallment(index, "amount", event.target.value)} />
              )}</Field>
            </div>
          ))}
          <div className="flex flex-wrap gap-2">
            <Button type="button" disabled={installments.length >= 12} onClick={() => setInstallments([...installments, { due_date: "", amount: "" }])}>Add installment</Button>
            {installments.length > 2 && <Button type="button" onClick={() => setInstallments(installments.slice(0, -1))}>Remove last installment</Button>}
            <Button type="submit" variant="primary" loading={busy === "schedule"}>Request approval</Button>
          </div>
        </form>
      </Modal>
      {tab === "approvals" && (data.approvals.length ? <div className="space-y-3">{data.approvals.map((a) => <ApprovalCard key={a.id} a={a} onDone={reload} />)}</div> : <Card><Empty title="No approvals for this case" body="Settlements beyond your discount limit appear here." /></Card>)}
    </>
  );
}
