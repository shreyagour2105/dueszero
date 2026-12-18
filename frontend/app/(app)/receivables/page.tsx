"use client";

import Link from "next/link";
import { useState } from "react";
import { api, ApiError, useApi, type Invoice } from "@/lib/api";
import { date, inr } from "@/lib/format";
import { Button, Card, Empty, ErrorState, Field, Input, Modal, PageHeader, Select, Skeleton, StatusBadge } from "@/components/ui";

const STATUSES = ["open", "partially_paid", "disputed", "paid"];

export default function Receivables() {
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const qs = new URLSearchParams({ ...(status && { status }), ...(q && { q }) }).toString();
  const { data, error, loading, reload } = useApi<{ items: Invoice[]; total: number }>(`/invoices${qs ? "?" + qs : ""}`);
  const [open, setOpen] = useState(false);
  return (
    <>
      <PageHeader title="Invoices" sub="Every receivable, with outstanding balance computed from reconciled payments." actions={<Button variant="primary" onClick={() => setOpen(true)}>New invoice</Button>} />
      <div className="flex flex-wrap gap-2 mb-3">
        <div className="w-64"><Input aria-label="Search invoices" placeholder="Search invoice or buyer" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        <div className="w-44"><Select aria-label="Filter by status" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All statuses</option>{STATUSES.map((s) => <option key={s} value={s}>{s.replace("_", " ")}</option>)}
        </Select></div>
      </div>
      {error && <ErrorState error={error} retry={reload} />}
      <Card className="overflow-x-auto">
        {loading && !data && <Skeleton rows={5} />}
        {data && !data.items.length && <Empty title={q || status ? "No invoices match" : "No invoices yet"} body={q || status ? "Adjust the filters." : "Add an invoice or upload one from Documents."} />}
        {data && data.items.length > 0 && (
          <table className="dz">
            <thead><tr><th>Invoice</th><th>Buyer</th><th>Due</th><th className="num">Amount</th><th className="num">Received</th><th className="num">Waived</th><th className="num">Outstanding</th><th className="num">Overdue</th><th>Status</th></tr></thead>
            <tbody>
              {data.items.map((i) => (
                <tr key={i.id}>
                  <td className="font-medium">{i.case_id ? <Link className="text-primary underline underline-offset-2" href={`/cases/${i.case_id}`}>{i.invoice_number}</Link> : i.invoice_number}</td>
                  <td>{i.buyer_name}</td><td>{date(i.due_date)}</td>
                  <td className="num">{inr(i.amount)}</td><td className="num">{inr(i.paid_amount)}</td><td className="num">{inr(i.waived_amount ?? "0")}</td><td className="num font-medium">{inr(i.outstanding)}</td>
                  <td className="num">{i.days_overdue ? `${i.days_overdue} d` : "-"}</td><td><StatusBadge status={i.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
      <NewInvoice open={open} onClose={() => setOpen(false)} onDone={() => { setOpen(false); reload(); }} />
    </>
  );
}

function NewInvoice({ open, onClose, onDone }: { open: boolean; onClose: () => void; onDone: () => void }) {
  const blank = { invoice_number: "", buyer_name: "", buyer_domain: "", buyer_email: "", amount: "", issue_date: "", due_date: "" };
  const [v, setV] = useState(blank);
  const [errs, setErrs] = useState<Record<string, string>>({});
  const [formErr, setFormErr] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof blank) => (e: React.ChangeEvent<HTMLInputElement>) => setV({ ...v, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault(); setFormErr("");
    const er: Record<string, string> = {};
    if (!v.invoice_number.trim()) er.invoice_number = "Required.";
    if (!v.buyer_name.trim()) er.buyer_name = "Required.";
    if (!/^\d+(\.\d{1,2})?$/.test(v.amount) || Number(v.amount) <= 0) er.amount = "Enter a positive amount, e.g. 120000.00.";
    if (!v.issue_date) er.issue_date = "Required.";
    if (!v.due_date) er.due_date = "Required."; else if (v.issue_date && v.due_date < v.issue_date) er.due_date = "Due date is before issue date.";
    setErrs(er);
    if (Object.keys(er).length) return;
    setBusy(true);
    try { await api.post("/invoices", { ...v, buyer_domain: v.buyer_domain || null, buyer_email: v.buyer_email.trim() || null }); setV(blank); onDone(); }
    catch (x) { setFormErr((x as ApiError).message); } finally { setBusy(false); }
  }
  return (
    <Modal open={open} onClose={onClose} title="New invoice">
      <form onSubmit={submit} noValidate className="space-y-3">
        {formErr && <p role="alert" className="text-xs text-danger">{formErr}</p>}
        <Field label="Invoice number" error={errs.invoice_number}>{(id) => <Input id={id} value={v.invoice_number} onChange={set("invoice_number")} />}</Field>
        <Field label="Buyer name" error={errs.buyer_name}>{(id) => <Input id={id} value={v.buyer_name} onChange={set("buyer_name")} />}</Field>
        <Field label="Buyer email (optional)" hint="Use the verified accounts address for real reminders.">{(id) => <Input id={id} type="email" value={v.buyer_email} onChange={set("buyer_email")} />}</Field>
        <Field label="Buyer domain (optional)" hint="Used for company verification.">{(id) => <Input id={id} value={v.buyer_domain} onChange={set("buyer_domain")} placeholder="example.com" />}</Field>
        <Field label="Amount (INR)" error={errs.amount}>{(id) => <Input id={id} inputMode="decimal" value={v.amount} onChange={set("amount")} placeholder="120000.00" />}</Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Issue date" error={errs.issue_date}>{(id) => <Input id={id} type="date" value={v.issue_date} onChange={set("issue_date")} />}</Field>
          <Field label="Due date" error={errs.due_date}>{(id) => <Input id={id} type="date" value={v.due_date} onChange={set("due_date")} />}</Field>
        </div>
        <div className="flex justify-end gap-2 pt-1"><Button type="button" onClick={onClose}>Cancel</Button><Button type="submit" variant="primary" loading={busy}>Create invoice</Button></div>
      </form>
    </Modal>
  );
}
