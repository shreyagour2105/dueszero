"use client";

import { useState } from "react";
import { api, ApiError, useApi, type Integration } from "@/lib/api";
import { time } from "@/lib/format";
import { Badge, Button, Card, CardHeader, ErrorState, Field, Input, Notice, PageHeader, Skeleton, StatusBadge } from "@/components/ui";

type OrgSettings = { business_name: string; reminders_authorised: boolean; live_email_enabled: boolean; autonomous_recovery_enabled: boolean; max_auto_discount_pct: number; bank_rate: string; timezone: string };

export default function SettingsPage() {
  const settings = useApi<OrgSettings>("/settings");
  const integrations = useApi<{ items: Integration[]; email_status: string }>("/integrations");
  const [draft, setForm] = useState<OrgSettings | null>(null);
  const form = draft ?? settings.data;
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ tone: "good" | "bad"; text: string } | null>(null);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (!form) return;
    setBusy(true); setMsg(null);
    try {
      const updated = await api.put<OrgSettings>("/settings", {
        business_name: form.business_name,
        reminders_authorised: form.reminders_authorised,
        live_email_enabled: form.live_email_enabled,
        autonomous_recovery_enabled: form.autonomous_recovery_enabled,
        max_auto_discount_pct: Number(form.max_auto_discount_pct),
        bank_rate: form.bank_rate,
      });
      setForm(updated);
      integrations.reload();
      setMsg({ tone: "good", text: "Policy and workspace settings saved." });
    } catch (er) { setMsg({ tone: "bad", text: (er as ApiError).message }); }
    finally { setBusy(false); }
  }

  return (
    <>
      <PageHeader title="Integrations and settings" sub="Configure recovery policy limits and inspect live status of connected sponsor services." />
      <div className="grid grid-cols-1 lg:grid-cols-[1fr_1.1fr] gap-5 items-start">
        <Card>
          <CardHeader title="Recovery policy" sub="Enforced deterministically by the Security Gateway" />
          {settings.error && <div className="p-4"><ErrorState error={settings.error} retry={settings.reload} /></div>}
          {settings.loading && !settings.data && <Skeleton rows={5} />}
          {form && (
            <form onSubmit={save} className="p-4 space-y-4">
              {msg && <Notice tone={msg.tone}>{msg.text}</Notice>}
              <Field label="Business name">{(id) => <Input id={id} value={form.business_name} onChange={(e) => setForm({ ...form, business_name: e.target.value })} />}</Field>
              <Field label="Auto-approval settlement discount limit (%)" hint="Offers above this percentage escalate to the Approval Centre.">
                {(id) => <Input id={id} type="number" step="0.5" min="0" max="100" value={form.max_auto_discount_pct} onChange={(e) => setForm({ ...form, max_auto_discount_pct: Number(e.target.value) })} />}
              </Field>
              <Field label="RBI Bank Rate (% p.a.)" hint="Statutory MSMED Act interest is computed at 3x this rate.">
                {(id) => <Input id={id} value={form.bank_rate} onChange={(e) => setForm({ ...form, bank_rate: e.target.value })} />}
              </Field>
              <label className="flex items-center gap-2 text-[13px] cursor-pointer">
                <input type="checkbox" checked={form.reminders_authorised} onChange={(e) => setForm({ ...form, reminders_authorised: e.target.checked })} className="size-4 accent-primary" />
                <span>Authorise automated reminders (within 3 per 14 days cap)</span>
              </label>
              <label className="flex items-center gap-2 text-[13px] cursor-pointer">
                <input type="checkbox" checked={form.autonomous_recovery_enabled} onChange={(e) => setForm({ ...form, autonomous_recovery_enabled: e.target.checked })} className="size-4 accent-primary" />
                <span>Run scheduled reviews for overdue invoices</span>
              </label>
              <label className="flex items-start gap-2 text-[13px] cursor-pointer">
                <input type="checkbox" checked={!!form.live_email_enabled} onChange={(e) => setForm({ ...form, live_email_enabled: e.target.checked })} className="size-4 accent-primary mt-0.5" />
                <span>Enable real reminder emails to explicitly provided buyer addresses (requires configured Resend sender)</span>
              </label>
              <p className="text-xs text-muted">Scheduled reviews obey reminder policy. Demo cases always simulate emails. Turn real delivery on only when you have verified the recipient and permission to contact them.</p>
              <Button type="submit" variant="primary" loading={busy}>Save settings</Button>
            </form>
          )}
        </Card>

        <Card>
          <CardHeader title="Sponsor & platform integrations" sub="Secrets are read from backend/.env and never exposed" />
          {integrations.error && <div className="p-4"><ErrorState error={integrations.error} retry={integrations.reload} /></div>}
          {integrations.loading && !integrations.data && <Skeleton rows={4} />}
          {integrations.data && (
            <ul className="divide-y divide-line">
              <li className="p-4 flex items-center justify-between text-sm">Reminder email <Badge tone={integrations.data.email_status === "live_enabled" ? "good" : "neutral"}>{integrations.data.email_status === "live_enabled" ? "Live enabled" : "Simulated"}</Badge></li>
              {integrations.data.items.map((it) => (
                <li key={it.key} className="p-4 space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[14px] font-semibold">{it.name}</span>
                    <Badge tone={it.status === "verified" ? "good" : "neutral"}>{it.status[0].toUpperCase() + it.status.slice(1)}</Badge>
                  </div>
                  <p className="text-xs text-muted">{it.purpose}</p>
                  {it.last_call && (
                    <div className="flex items-center gap-2 text-xs pt-1">
                      <StatusBadge status={it.last_call.status} />
                      <span className="text-muted">{time(it.last_call.at)}</span>
                      <span className="truncate text-ink/80">{it.last_call.summary}</span>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}
