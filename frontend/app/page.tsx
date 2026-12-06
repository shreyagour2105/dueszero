import { ArrowRight, Check, FileSearch, Gauge, Landmark, MessageSquareText, Scale, ShieldCheck, Workflow } from "lucide-react";
import Link from "next/link";
import { Logo } from "@/components/logo";

const AGENTS = [
  { icon: Landmark, name: "Reconciliation", body: "Matches bank payments to invoices in exact decimal arithmetic. Rejects duplicates, overpayments and future-dated entries." },
  { icon: FileSearch, name: "Investigation", body: "Verifies the buyer company with Crustdata and retrieves public business evidence with Olostep." },
  { icon: Gauge, name: "Planning", body: "Builds a staged recovery plan from the real balance, ageing and buyer facts, and re-plans when facts change." },
  { icon: MessageSquareText, name: "Communication", body: "Sends authorised reminders inside frequency and tone limits. Classifies every buyer reply." },
  { icon: Scale, name: "Negotiation", body: "Evaluates settlement offers against your policy and escalates anything out of bounds to you." },
  { icon: ShieldCheck, name: "Compliance", body: "Computes MSMED Act interest, quarantines hostile documents, and keeps secrets out of every log." },
];

const CONTROLS = [
  "Instructions inside uploaded documents are data, never commands",
  "Settlements above your discount limit wait for human approval",
  "Reminders pause automatically when a buyer disputes an invoice",
  "Every tool call is policy-checked and written to an audit timeline",
];

export default function Landing() {
  return (
    <div className="bg-bg">
      <header className="border-b border-line bg-bg/95 sticky top-0 z-30">
        <div className="mx-auto max-w-6xl h-14 px-5 flex items-center justify-between">
          <Logo />
          <nav aria-label="Primary" className="hidden md:flex items-center gap-6 text-[13px] text-muted">
            <a href="#how" className="hover:text-ink">How it works</a>
            <a href="#agents" className="hover:text-ink">Agents</a>
            <a href="#controls" className="hover:text-ink">Controls</a>
          </nav>
          <div className="flex items-center gap-2">
            <Link href="/login" className="text-[13px] text-ink px-3 h-8 inline-flex items-center hover:underline underline-offset-4">Sign in</Link>
            <Link href="/signup" className="inline-flex items-center h-8 px-3 rounded-md bg-primary text-white text-[13px] hover:bg-primary-hover">Start recovering</Link>
          </div>
        </div>
      </header>

      <main>
        <section className="mx-auto max-w-6xl px-5 pt-16 pb-14 grid lg:grid-cols-[1.05fr_1fr] gap-12 items-center">
          <div>
            <p className="text-xs font-medium text-primary bg-accent-soft inline-block px-2 py-1 rounded-sm mb-5">For Indian MSMEs under the MSMED Act, 2006</p>
            <h1 className="text-[40px] leading-[1.1] font-semibold tracking-tight text-ink">Get paid. Move forward.</h1>
            <p className="mt-4 text-[16px] text-muted max-w-xl leading-relaxed">
              DuesZero is an autonomous recovery firm for overdue invoices. Six specialised agents reconcile payments, investigate the buyer, chase politely, handle disputes and prepare the evidence file. You approve only what falls outside your policy.
            </p>
            <div className="mt-7 flex flex-wrap items-center gap-3">
              <Link href="/signup" className="inline-flex items-center gap-2 h-10 px-4 rounded-md bg-primary text-white text-[14px] hover:bg-primary-hover">
                Create workspace <ArrowRight className="size-4" aria-hidden />
              </Link>
              <Link href="/login" className="inline-flex items-center h-10 px-4 rounded-md border border-line-strong bg-surface text-[14px] hover:bg-bg">Sign in to run the demo</Link>
            </div>
            <p className="mt-4 text-xs text-muted">Reminders are sent on a simulated channel until you connect your own email provider.</p>
          </div>

          <figure aria-label="Example recovery case" className="bg-surface border border-line rounded-lg overflow-hidden">
            <figcaption className="flex items-center justify-between px-4 py-2.5 border-b border-line text-xs">
              <span className="font-medium text-ink">Sample Buyer Pvt Ltd / INV-2026-0042</span>
              <span className="text-muted">Synthetic scenario</span>
            </figcaption>
            <div className="grid grid-cols-3 divide-x divide-line border-b border-line">
              {[["Invoiced", "₹1,20,000.00"], ["Received", "₹35,000.00"], ["Outstanding", "₹85,000.00"]].map(([k, v]) => (
                <div key={k} className="px-4 py-3"><p className="text-xs text-muted">{k}</p><p className="text-[15px] font-semibold tabular-nums mt-0.5">{v}</p></div>
              ))}
            </div>
            <ol className="text-[13px]">
              {[
                ["Reconciliation", "Matched ₹35,000 to invoice; balance recomputed", "ok"],
                ["Compliance", "Document quarantined, 3 embedded instructions rejected", "blocked"],
                ["Investigation", "Buyer verified against Crustdata", "ok"],
                ["Communication", "Authorised reminder sent (simulated)", "ok"],
                ["Negotiation", "30% discount exceeds 5% limit: owner approval required", "needs approval"],
              ].map(([a, t, s]) => (
                <li key={a} className="flex items-center gap-3 px-4 py-2 border-b border-line last:border-0">
                  <span className="w-28 shrink-0 text-xs font-medium text-primary">{a}</span>
                  <span className="flex-1 text-ink">{t}</span>
                  <span className={`text-[11px] px-1.5 h-5 inline-flex items-center rounded-sm border ${s === "ok" ? "bg-accent-soft border-[#cfe6a3] text-primary" : s === "blocked" ? "bg-danger-soft border-[#ecc3bf] text-danger" : "bg-warn-soft border-[#ecd9a3] text-warn"}`}>{s}</span>
                </li>
              ))}
            </ol>
          </figure>
        </section>

        <section id="how" className="border-y border-line bg-surface">
          <div className="mx-auto max-w-6xl px-5 py-14">
            <h2 className="text-[24px] font-semibold tracking-tight">From unpaid invoice to evidence file</h2>
            <div className="mt-8 grid md:grid-cols-4 gap-px bg-line border border-line rounded-lg overflow-hidden">
              {[
                ["1", "Ingest", "Upload an invoice. Fields are extracted; hostile text is quarantined."],
                ["2", "Reconcile", "Record payments. The balance is always computed, never typed."],
                ["3", "Recover", "Agents investigate, plan, remind and negotiate within policy."],
                ["4", "Prove", "Download a signed-off evidence report for escalation."],
              ].map(([n, t, b]) => (
                <div key={n} className="bg-surface p-5"><p className="text-xs text-muted font-mono">{n}</p><h3 className="mt-2 text-[15px] font-semibold">{t}</h3><p className="mt-1 text-[13px] text-muted">{b}</p></div>
              ))}
            </div>
          </div>
        </section>

        <section id="agents" className="mx-auto max-w-6xl px-5 py-14">
          <h2 className="text-[24px] font-semibold tracking-tight">Six agents, each with its own tools</h2>
          <p className="mt-2 text-[14px] text-muted max-w-2xl">Every agent acts only through registered tools. Each call is authorised by a deterministic policy engine that no document or message can influence.</p>
          <div className="mt-7 grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {AGENTS.map(({ icon: Icon, name, body }) => (
              <article key={name} className="bg-surface border border-line rounded-lg p-5">
                <Icon className="size-4 text-primary" aria-hidden />
                <h3 className="mt-3 text-[14px] font-semibold">{name}</h3>
                <p className="mt-1 text-[13px] text-muted leading-relaxed">{body}</p>
              </article>
            ))}
          </div>
        </section>

        <section id="controls" className="bg-primary text-white">
          <div className="mx-auto max-w-6xl px-5 py-14 grid lg:grid-cols-2 gap-10 items-center">
            <div>
              <Workflow className="size-5 text-accent" aria-hidden />
              <h2 className="mt-3 text-[24px] font-semibold tracking-tight">Autonomy with a short leash</h2>
              <p className="mt-2 text-[14px] text-white/70 max-w-md">You set the limits once. DuesZero works inside them and stops where you said it should.</p>
            </div>
            <ul className="space-y-3">
              {CONTROLS.map((c) => (
                <li key={c} className="flex gap-3 text-[14px]"><Check className="size-4 mt-0.5 text-accent shrink-0" aria-hidden />{c}</li>
              ))}
            </ul>
          </div>
        </section>
      </main>

      <footer className="border-t border-line">
        <div className="mx-auto max-w-6xl px-5 py-6 flex flex-wrap items-center justify-between gap-3 text-xs text-muted">
          <Logo />
          <p>Built for Homingo Hack Days 2026, Track A2. Evidence preparation, not legal advice.</p>
        </div>
      </footer>
    </div>
  );
}
