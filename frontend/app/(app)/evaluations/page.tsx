"use client";

import { Play } from "lucide-react";
import { useState } from "react";
import { api, ApiError, useApi, type EvalRun } from "@/lib/api";
import { time, title } from "@/lib/format";
import { Badge, Button, Card, CardHeader, Empty, ErrorState, Notice, PageHeader, Skeleton, Stat } from "@/components/ui";

export default function EvaluationsPage() {
  const { data, error, loading, reload } = useApi<{ items: EvalRun[] }>("/evaluations");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const latest = data?.items[0];

  async function runSuite() {
    setBusy(true); setErr("");
    try { await api.post("/evaluations/run"); reload(); }
    catch (e) { setErr((e as ApiError).message); }
    finally { setBusy(false); }
  }

  return (
    <>
      <PageHeader title="Evaluations" sub="Executable security and correctness suites: prompt injection detection, policy gateway enforcement, Decimal financial accuracy, extraction and secret redaction."
        actions={<Button variant="primary" loading={busy} onClick={runSuite}><Play className="size-3.5" aria-hidden />Run evaluation suite</Button>} />
      {err && <div className="mb-4"><Notice tone="bad">{err}</Notice></div>}
      {error && <ErrorState error={error} retry={reload} />}
      {loading && !data && <Card><Skeleton rows={5} /></Card>}
      {data && !latest && <Card><Empty title="No evaluation runs yet" body="Run the suite to execute all deterministic checks against the live engine." action={<Button variant="primary" loading={busy} onClick={runSuite}>Run evaluation suite</Button>} /></Card>}

      {latest && (
        <div className="space-y-5">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <Stat label="Latest pass rate" value={`${latest.passed} / ${latest.total}`} tone={latest.passed === latest.total ? "good" : "bad"} sub={time(latest.created_at)} />
            <Stat label="Suites" value={String(Object.keys(latest.suites).length)} />
            <Stat label="Failures" value={String(latest.total - latest.passed)} tone={latest.total - latest.passed > 0 ? "bad" : undefined} />
            <Stat label="Recorded runs" value={String(data?.items.length || 0)} />
          </div>

          <div className="grid md:grid-cols-2 gap-4">
            {Object.entries(latest.suites).map(([name, s]) => (
              <Card key={name}>
                <CardHeader title={title(name)} action={<Badge tone={s.passed === s.total ? "good" : "bad"}>{s.passed}/{s.total} passed</Badge>} />
                <ul className="divide-y divide-line max-h-64 overflow-y-auto">
                  {s.cases.map((c, idx) => (
                    <li key={idx} className="flex items-start justify-between gap-2 px-4 py-2 text-xs">
                      <span className="text-ink">{c.name}</span>
                      <Badge tone={c.pass ? "good" : "bad"}>{c.pass ? "pass" : "fail"}</Badge>
                    </li>
                  ))}
                </ul>
              </Card>
            ))}
          </div>
        </div>
      )}
    </>
  );
}
