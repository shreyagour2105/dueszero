"use client";

import { Activity, BarChart3, Building2, CheckSquare, FileText, FlaskConical, FolderKanban, GitBranch, LayoutDashboard, LogOut, Menu, MessageSquare, Play, Receipt, Scale, Settings, Workflow, X } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Suspense, useEffect, useState, useSyncExternalStore } from "react";
import { Logo } from "@/components/logo";
import { session, useApi, type Dashboard } from "@/lib/api";
import { cn } from "@/lib/utils";

const NAV = [
  { label: "Workspace", items: [
    { href: "/dashboard", label: "Overview", icon: LayoutDashboard },
    { href: "/demo", label: "Autonomous demo", icon: Play },
  ] },
  { label: "Receivables", items: [
    { href: "/receivables", label: "Invoices", icon: Receipt },
    { href: "/documents", label: "Documents", icon: FileText },
    { href: "/reconciliation", label: "Reconciliation", icon: Scale },
  ] },
  { label: "Recovery", items: [
    { href: "/cases", label: "Cases", icon: FolderKanban },
    { href: "/evidence", label: "Evidence graph", icon: GitBranch },
    { href: "/activity", label: "Agent activity", icon: Activity },
    { href: "/buyers", label: "Buyer intelligence", icon: Building2 },
    { href: "/simulator", label: "Communication", icon: MessageSquare },
    { href: "/approvals", label: "Approvals", icon: CheckSquare, badge: true },
  ] },
  { label: "Operations", items: [
    { href: "/automations", label: "Automations", icon: Workflow },
    { href: "/reports", label: "Reports", icon: BarChart3 },
    { href: "/evaluations", label: "Evaluations", icon: FlaskConical },
    { href: "/settings", label: "Settings", icon: Settings },
  ] },
];

const subscribe = (callback: () => void) => {
  window.addEventListener("storage", callback);
  return () => window.removeEventListener("storage", callback);
};
const serverSnapshot = () => null;

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <Suspense fallback={<div className="min-h-screen grid place-items-center text-muted text-[13px]" aria-busy="true">Loading workspace</div>}>
      <AppLayoutInner>{children}</AppLayoutInner>
    </Suspense>
  );
}

function AppLayoutInner({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const path = usePathname();
  const email = useSyncExternalStore(subscribe, () => session.token() ? session.user()?.email ?? null : null, serverSnapshot);
  const [menuPath, setMenuPath] = useState<string | null>(null);
  const { data: dash } = useApi<Dashboard>(email ? "/dashboard" : null);

  useEffect(() => {
    if (!session.token() || !session.user()) router.replace("/login");
  }, [email, router]);

  if (!email) return <div className="min-h-screen grid place-items-center text-muted text-[13px]" aria-busy="true">Loading workspace</div>;
  const pending = dash?.counts.pending_approvals ?? 0;

  const sidebar = (
    <nav aria-label="Main" className="flex-1 overflow-y-auto px-3 py-3 space-y-5">
      {NAV.map((g) => (
        <div key={g.label}>
          <p className="px-2 mb-1 text-[11px] uppercase tracking-wide text-muted">{g.label}</p>
          <ul className="space-y-0.5">
            {g.items.map((i) => {
              const active = path === i.href || (i.href !== "/dashboard" && path.startsWith(i.href));
              return (
                <li key={i.href}>
                  <Link href={i.href} onClick={() => setMenuPath(null)} aria-current={active ? "page" : undefined}
                    className={cn("flex items-center gap-2.5 h-8 px-2 rounded-md text-[13px]", active ? "bg-accent-soft text-primary font-medium" : "text-ink/80 hover:bg-black/5")}>
                    <i.icon className="size-4 shrink-0" aria-hidden />
                    <span className="flex-1">{i.label}</span>
                    {"badge" in i && pending > 0 && <span className="text-[11px] min-w-5 h-5 px-1 grid place-items-center rounded-sm bg-warn-soft text-warn border border-[#ecd9a3]">{pending}</span>}
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[232px_1fr]">
      <aside className="hidden lg:flex flex-col border-r border-line bg-surface sticky top-0 h-screen">
        <div className="h-14 px-4 flex items-center border-b border-line"><Logo href="/dashboard" /></div>
        {sidebar}
      </aside>
      {menuPath === path && (
        <div className="lg:hidden fixed inset-0 z-40 bg-black/30" onClick={() => setMenuPath(null)}>
          <aside className="w-64 h-full bg-surface flex flex-col" onClick={(e) => e.stopPropagation()}>
            <div className="h-14 px-4 flex items-center justify-between border-b border-line"><Logo href="/dashboard" /><button aria-label="Close menu" onClick={() => setMenuPath(null)}><X className="size-4" /></button></div>
            {sidebar}
          </aside>
        </div>
      )}
      <div className="min-w-0 flex flex-col">
        <header className="h-14 px-4 lg:px-8 border-b border-line bg-surface flex items-center justify-between sticky top-0 z-30">
          <button className="lg:hidden" aria-label="Open menu" onClick={() => setMenuPath(path)}><Menu className="size-5" /></button>
          <p className="hidden lg:block text-xs text-muted">Simulated communication channel active. No real emails are sent.</p>
          <div className="flex items-center gap-3 ml-auto">
            <span className="text-[13px] text-muted hidden sm:inline">{email}</span>
            <button onClick={() => { session.clear(); router.replace("/login"); }} className="inline-flex items-center gap-1.5 text-[13px] text-ink/80 hover:text-ink h-8 px-2 rounded-md hover:bg-black/5">
              <LogOut className="size-4" aria-hidden />Sign out
            </button>
          </div>
        </header>
        <main className="px-4 lg:px-8 py-6 max-w-[1280px] w-full fade-in">{children}</main>
      </div>
    </div>
  );
}
