"use client";

import { useState } from "react";
import { api, ApiError, useApi, type Invoice, type Payment } from "@/lib/api";
import { date, inr } from "@/lib/format";
import { Button, Card, CardHeader, Empty, ErrorState, Field, Input, Notice, PageHeader, Select, Skeleton } from "@/components/ui";

export default function Reconciliation() {
  const invs = useApi<{ items: Invoice[] }>("/invoices");
  const pays = useApi<{ items: Payment[] }>("/payments");
  const open = (invs.data?.items || []).filter((i) => Number(i.outstanding) > 0);
  const blank = { invoice_id: "", amount: "", reference: "", payment_date: new Date().toISOString().slice(0, 10) };
  const [v, setV] = useState(blank);
  const [errs, setErrs] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState<{ tone: "good" | "bad"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const sel = open.find((i) => i.id === v.invoice_id);
  const set = (k: keyof typeof blank) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setV({ ...v, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault(); setMsg(null);
    const er: Record<string, string> = {};
    if (!v.invoice_id) er.invoice_id = "Select an invoice.";
    if (!/^\d+(\.\d{1,2})?$/.test(v.amount) || Number(v.amount) <= 0) er.amount = "Enter a positive amount.";
    else if (sel && Number(v.amount) > Number(sel.settlement_remaining ?? sel.outstanding)) er.amount = `Exceeds payable balance ${inr(sel.settlement_remaining ?? sel.outstanding)}.`;
    if (!v.reference.trim()) er.reference = "Bank reference (UTR) is required.";
    if (v.payment_date > new Date().toISOString().slice(0, 10)) er.payment_date = "Cannot be in the future.";
    setErrs(er);
    if (Object.keys(er).length) return;
    setBusy(true);
    try {
      const r = await api.post<{ outstanding: string; invoice_status: string }>("/payments", v);
      setMsg({ tone: "good", text: `Payment matched. Outstanding balance is now ${inr(r.outstanding)} (${r.invoice_status.replace("_", " ")}).` });
      setV(blank); invs.reload(); pays.reload();
    } catch (x) { setMsg({ tone: "bad", text: (x as ApiError).message }); } finally { setBusy(false); }
  }

  return (
    <>
      <PageHeader title="Payment reconciliation" sub="Match incoming bank payments to invoices. Balances are recomputed in exact decimal arithmetic; duplicates and overpayments are rejected." />
      <div className="grid grid-cols-1 lg:grid-cols-[340px_1fr] gap-5 items-start">
        <Card>
          <CardHeader title="Record payment" />
          <form onSubmit={submit} noValidate className="p-4 space-y-3">
            {msg && <Notice tone={msg.tone}>{msg.text}</Notice>}
            <Field label="Invoice" error={errs.invoice_id}>{(id) => (
              <Select id={id} value={v.invoice_id} onChange={set("invoice_id")}>
                <option value="">Select invoice</option>
                {open.map((i) => <option key={i.id} value={i.id}>{i.invoice_number} · {i.buyer_name} · {inr(i.settlement_remaining ?? i.outstanding, true)} due</option>)}
              </Select>)}
            </Field>
            {sel && <p className="text-xs text-muted -mt-1">Outstanding before this payment: <span className="font-medium text-ink">{inr(sel.outstanding)}</span>{sel.settlement_remaining !== undefined && <> · Agreed settlement payment remaining: {inr(sel.settlement_remaining)}</>}</p>}
            <Field label="Amount (INR)" error={errs.amount}>{(id) => <Input id={id} inputMode="decimal" value={v.amount} onChange={set("amount")} placeholder="35000.00" />}</Field>
            <Field label="Bank reference (UTR)" error={errs.reference}>{(id) => <Input id={id} value={v.reference} onChange={set("reference")} />}</Field>
            <Field label="Payment date" error={errs.payment_date}>{(id) => <Input id={id} type="date" value={v.payment_date} onChange={set("payment_date")} />}</Field>
            <Button type="submit" variant="primary" loading={busy} className="w-full h-9">Reconcile payment</Button>
          </form>
        </Card>
        <div className="min-w-0 space-y-5">
          {(invs.error || pays.error) && <ErrorState error={(invs.error || pays.error)!} retry={() => { invs.reload(); pays.reload(); }} />}
          <Card className="overflow-x-auto">
            <CardHeader title="Payments" sub="Confirmed against invoices" />
            {pays.loading && !pays.data && <Skeleton rows={3} />}
            {pays.data && !pays.data.items.length && <Empty title="No payments recorded" body="Record a payment to reconcile it against an invoice." />}
            {pays.data && pays.data.items.length > 0 && (
              <table className="dz"><thead><tr><th>Date</th><th>Invoice</th><th>Reference</th><th>Method</th><th className="num">Amount</th></tr></thead>
                <tbody>{pays.data.items.map((p) => <tr key={p.id}><td>{date(p.payment_date)}</td><td>{p.invoice_number}</td><td className="font-mono text-xs">{p.reference}</td><td>{p.method.replace("_", " ")}</td><td className="num">{inr(p.amount)}</td></tr>)}</tbody></table>
            )}
          </Card>
          <Card className="overflow-x-auto">
            <CardHeader title="Open balances" />
            {open.length === 0 ? <Empty title="Nothing outstanding" /> : (
              <table className="dz"><thead><tr><th>Invoice</th><th>Buyer</th><th className="num">Invoice</th><th className="num">Received</th><th className="num">Outstanding</th></tr></thead>
                <tbody>{open.map((i) => <tr key={i.id}><td>{i.invoice_number}</td><td>{i.buyer_name}</td><td className="num">{inr(i.amount)}</td><td className="num">{inr(i.paid_amount)}</td><td className="num font-medium">{inr(i.outstanding)}</td></tr>)}</tbody></table>
            )}
          </Card>
        </div>
      </div>
    </>
  );
}
