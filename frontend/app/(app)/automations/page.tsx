"use client";

import { Play, Trash2 } from "lucide-react";
import { useState } from "react";
import { api, ApiError, useApi, type Automation } from "@/lib/api";
import { time } from "@/lib/format";
import { Button, Card, CardHeader, Empty, ErrorState, Field, Input, Notice, PageHeader, Select, Skeleton, StatusBadge } from "@/components/ui";

export default function AutomationsPage() {
  const { data, error, loading, reload } = useApi<{ items: Automation[]; n8n_configured: boolean; events: string[] }>("/automations");
  const [name, setName] = useState("");
  const [event, setEvent] = useState("reminder.sent");
  const [busy, setBusy] = useState("");
  const [msg, setMsg] = useState<{ tone: "good" | "warn" | "bad"; text: string } | null>(null);

  async function create(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) { setMsg({ tone: "bad", text: "Enter an automation name." }); return; }
    setBusy("create"); setMsg(null);
    try {
      await api.post("/automations", { name: name.trim(), event, enabled: true });
      setName("");
      setMsg({ tone: "good", text: "Automation rule added." });
      reload();
    } catch (er) { setMsg({ tone: "bad", text: (er as ApiError).message }); }
    finally { setBusy(""); }
  }

  async function toggle(a: Automation) {
    setBusy(a.id); setMsg(null);
    try { await api.patch(`/automations/${a.id}?enabled=${!a.enabled}`); reload(); }
    catch (er) { setMsg({ tone: "bad", text: (er as ApiError).message }); }
    finally { setBusy(""); }
  }

  async function test(a: Automation) {
    setBusy("test-" + a.id); setMsg(null);
    try {
      const r = await api.post<{ triggered: number; results: { status: string; detail?: string; error?: string }[] }>(`/automations/${a.id}/test`);
      const first = r.results[0];
      if (!first) setMsg({ tone: "warn", text: "No webhook triggered." });
      else if (first.status === "delivered") setMsg({ tone: "good", text: `Webhook delivered to n8n for ${a.event}.` });
      else setMsg({ tone: "warn", text: first.detail || first.error || `Status: ${first.status}` });
      reload();
    } catch (er) { setMsg({ tone: "bad", text: (er as ApiError).message }); }
    finally { setBusy(""); }
  }

  async function remove(a: Automation) {
    setBusy("del-" + a.id); setMsg(null);
    try { await api.del(`/automations/${a.id}`); reload(); }
    catch (er) { setMsg({ tone: "bad", text: (er as ApiError).message }); }
    finally { setBusy(""); }
  }

  return (
    <>
      <PageHeader title="Automations" sub="Trigger n8n webhooks when recovery events occur. Payloads are HMAC-signed when N8N_WEBHOOK_SECRET is configured." />
      {data && !data.n8n_configured && (
        <div className="mb-4"><Notice tone="warn">n8n is not configured (N8N_BASE_URL not set in backend/.env). Events are logged locally without external delivery.</Notice></div>
      )}
      {msg && <div className="mb-4"><Notice tone={msg.tone}>{msg.text}</Notice></div>}
      {error && <ErrorState error={error} retry={reload} />}

      <div className="grid grid-cols-1 lg:grid-cols-[320px_1fr] gap-5 items-start">
        <Card>
          <CardHeader title="New webhook rule" />
          <form onSubmit={create} className="p-4 space-y-3">
            <Field label="Rule name">{(id) => <Input id={id} value={name} onChange={(e) => setName(e.target.value)} placeholder="Notify Slack on dispute" maxLength={80} />}</Field>
            <Field label="Trigger event">{(id) => (
              <Select id={id} value={event} onChange={(e) => setEvent(e.target.value)}>
                {(data?.events || ["reminder.sent", "case.disputed", "approval.requested", "approval.decided"]).map((ev) => (
                  <option key={ev} value={ev}>{ev}</option>
                ))}
              </Select>
            )}</Field>
            <Button type="submit" variant="primary" loading={busy === "create"} className="w-full h-9">Create rule</Button>
          </form>
        </Card>

        <Card className="overflow-x-auto">
          <CardHeader title="Configured rules" sub="Exportable n8n workflow templates are stored in automation/n8n/" />
          {loading && !data && <Skeleton rows={4} />}
          {data && !data.items.length && <Empty title="No automation rules" body="Create a rule to forward recovery events to n8n." />}
          {data && data.items.length > 0 && (
            <table className="dz">
              <thead><tr><th>Name</th><th>Event</th><th className="num">Runs</th><th>Last run</th><th>Status</th><th></th></tr></thead>
              <tbody>{data.items.map((a) => (
                <tr key={a.id}>
                  <td className="font-medium">{a.name}</td>
                  <td className="font-mono text-xs">{a.event}</td>
                  <td className="num">{a.runs}</td>
                  <td>{time(a.last_run)}</td>
                  <td>{a.last_status ? <StatusBadge status={a.last_status} /> : <span className="text-muted text-xs">{a.enabled ? "Enabled" : "Paused"}</span>}</td>
                  <td className="text-right space-x-1 whitespace-nowrap">
                    <Button size="sm" loading={busy === "test-" + a.id} onClick={() => test(a)}><Play className="size-3" aria-hidden />Test</Button>
                    <Button size="sm" variant="ghost" loading={busy === a.id} onClick={() => toggle(a)}>{a.enabled ? "Pause" : "Enable"}</Button>
                    <Button size="sm" variant="ghost" aria-label={`Delete ${a.name}`} loading={busy === "del-" + a.id} onClick={() => remove(a)}><Trash2 className="size-3.5 text-danger" /></Button>
                  </td>
                </tr>
              ))}</tbody>
            </table>
          )}
        </Card>
      </div>
    </>
  );
}
