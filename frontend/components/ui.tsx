"use client";

import { AlertTriangle, Loader2, Inbox, X } from "lucide-react";
import Link from "next/link";
import { useEffect, useId, useRef, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from "react";
import { cn } from "@/lib/utils";
import { title } from "@/lib/format";

type BtnProps = ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "ghost" | "danger" | "accent"; size?: "sm" | "md"; loading?: boolean };
export function Button({ variant = "secondary", size = "md", loading, className, children, disabled, ...rest }: BtnProps) {
  const v = {
    primary: "bg-primary text-white hover:bg-primary-hover border-primary",
    accent: "bg-accent text-primary hover:brightness-95 border-accent font-medium",
    secondary: "bg-surface text-ink hover:bg-bg border-line-strong",
    ghost: "bg-transparent text-muted hover:text-ink hover:bg-black/5 border-transparent",
    danger: "bg-surface text-danger hover:bg-danger-soft border-line-strong",
  }[variant];
  return (
    <button
      {...rest}
      disabled={disabled || loading}
      className={cn(
        "inline-flex items-center justify-center gap-1.5 rounded-md border transition-colors disabled:opacity-50 disabled:cursor-not-allowed whitespace-nowrap",
        size === "sm" ? "h-7 px-2.5 text-xs" : "h-8 px-3 text-[13px]", v, className,
      )}
    >
      {loading && <Loader2 className="size-3.5 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

export function LinkButton({ href, children, variant = "secondary", size = "md", className }: { href: string; children: ReactNode; variant?: BtnProps["variant"]; size?: "sm" | "md"; className?: string }) {
  const v = { primary: "bg-primary text-white hover:bg-primary-hover border-primary", accent: "bg-accent text-primary border-accent font-medium hover:brightness-95", secondary: "bg-surface text-ink hover:bg-bg border-line-strong", ghost: "border-transparent text-muted hover:text-ink", danger: "" }[variant || "secondary"];
  return <Link href={href} className={cn("inline-flex items-center justify-center gap-1.5 rounded-md border transition-colors whitespace-nowrap", size === "sm" ? "h-7 px-2.5 text-xs" : "h-8 px-3 text-[13px]", v, className)}>{children}</Link>;
}

export function Card({ children, className }: { children: ReactNode; className?: string }) {
  return <section className={cn("min-w-0 bg-surface border border-line rounded-lg", className)}>{children}</section>;
}

export function CardHeader({ title: t, sub, action }: { title: string; sub?: string; action?: ReactNode }) {
  return (
    <header className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 border-b border-line">
      <div>
        <h2 className="text-[13px] font-semibold text-ink">{t}</h2>
        {sub && <p className="text-xs text-muted mt-0.5">{sub}</p>}
      </div>
      {action}
    </header>
  );
}

const TONES: Record<string, string> = {
  neutral: "bg-bg text-muted border-line",
  good: "bg-accent-soft text-primary border-[#cfe6a3]",
  warn: "bg-warn-soft text-warn border-[#ecd9a3]",
  bad: "bg-danger-soft text-danger border-[#ecc3bf]",
  info: "bg-info-soft text-info border-[#bcd6e0]",
};
export function Badge({ children, tone = "neutral" }: { children: ReactNode; tone?: keyof typeof TONES | string }) {
  return <span className={cn("inline-flex items-center h-5 px-1.5 rounded-sm border text-[11px] font-medium whitespace-nowrap", TONES[tone] || TONES.neutral)}>{children}</span>;
}

const STATUS_TONE: Record<string, string> = {
  open: "info", partially_paid: "info", paid: "good", disputed: "bad", overdue: "warn", cancelled: "neutral",
  investigated: "info", plan_active: "info", awaiting_approval: "warn", settlement_agreed: "good", closed: "neutral",
  ok: "good", blocked: "bad", needs_approval: "warn", error: "bad", pending: "warn", approved: "good", rejected: "bad",
  verified: "good", no_match: "warn", unverified: "neutral", quarantined: "bad", extracted: "good", needs_review: "warn", imported: "good",
  delivered: "good", failed: "bad", not_configured: "neutral",
};
export function StatusBadge({ status }: { status: string }) {
  return <Badge tone={STATUS_TONE[status] || "neutral"}>{title(status)}</Badge>;
}

export function PageHeader({ title: t, sub, actions }: { title: string; sub?: string; actions?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3 mb-5">
      <div>
        <h1 className="text-[20px] font-semibold tracking-tight text-ink">{t}</h1>
        {sub && <p className="text-[13px] text-muted mt-0.5 max-w-2xl">{sub}</p>}
      </div>
      <div className="flex flex-wrap items-center gap-2">{actions}</div>
    </div>
  );
}

export function Stat({ label, value, sub, tone }: { label: string; value: string; sub?: string; tone?: "bad" | "good" }) {
  return (
    <div className="bg-surface border border-line rounded-lg px-4 py-3">
      <p className="text-xs text-muted">{label}</p>
      <p className={cn("text-[22px] font-semibold tracking-tight mt-1 tabular-nums", tone === "bad" && "text-danger", tone === "good" && "text-primary")}>{value}</p>
      {sub && <p className="text-xs text-muted mt-0.5">{sub}</p>}
    </div>
  );
}

export function Field({ label, error, hint, children }: { label: string; error?: string; hint?: string; children: (id: string) => ReactNode }) {
  const id = useId();
  return (
    <div className="space-y-1">
      <label htmlFor={id} className="block text-xs font-medium text-ink">{label}</label>
      {children(id)}
      {hint && !error && <p className="text-xs text-muted">{hint}</p>}
      {error && <p role="alert" className="text-xs text-danger">{error}</p>}
    </div>
  );
}

const inputCls = "w-full h-8 px-2.5 rounded-md border border-line-strong bg-surface text-[13px] placeholder:text-[#9aa49c] focus:border-primary disabled:bg-bg";
export function Input(p: InputHTMLAttributes<HTMLInputElement>) { return <input {...p} className={cn(inputCls, p.className)} />; }
export function Select(p: SelectHTMLAttributes<HTMLSelectElement>) { return <select {...p} className={cn(inputCls, "pr-6", p.className)} />; }
export function Textarea(p: TextareaHTMLAttributes<HTMLTextAreaElement>) { return <textarea {...p} className={cn(inputCls, "h-auto py-2 min-h-20", p.className)} />; }

export function Empty({ title: t, body, action }: { title: string; body?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center text-center py-12 px-6">
      <Inbox className="size-5 text-muted mb-2" aria-hidden />
      <p className="text-[13px] font-medium text-ink">{t}</p>
      {body && <p className="text-xs text-muted mt-1 max-w-sm">{body}</p>}
      {action && <div className="mt-3">{action}</div>}
    </div>
  );
}

export function ErrorState({ error, retry }: { error: { message: string }; retry?: () => void }) {
  return (
    <div role="alert" className="flex items-start gap-2 border border-[#ecc3bf] bg-danger-soft text-danger rounded-md px-3 py-2.5 text-[13px]">
      <AlertTriangle className="size-4 mt-0.5 shrink-0" aria-hidden />
      <div className="flex-1">{error.message}</div>
      {retry && <button onClick={retry} className="underline underline-offset-2 text-xs">Retry</button>}
    </div>
  );
}

export function Notice({ tone = "info", children }: { tone?: "info" | "warn" | "good" | "bad"; children: ReactNode }) {
  const c = { info: "bg-info-soft border-[#bcd6e0] text-info", warn: "bg-warn-soft border-[#ecd9a3] text-warn", good: "bg-accent-soft border-[#cfe6a3] text-primary", bad: "bg-danger-soft border-[#ecc3bf] text-danger" }[tone];
  return <div role={tone === "bad" ? "alert" : "status"} className={cn("border rounded-md px-3 py-2 text-[13px]", c)}>{children}</div>;
}

export function Skeleton({ rows = 4 }: { rows?: number }) {
  return (
    <div className="p-4 space-y-2.5" aria-busy="true" aria-label="Loading">
      {Array.from({ length: rows }).map((_, i) => <div key={i} className="skeleton h-4" style={{ width: `${95 - ((i * 13) % 40)}%` }} />)}
    </div>
  );
}

export function Modal({ open, onClose, title: t, children }: { open: boolean; onClose: () => void; title: string; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const prev = document.activeElement as HTMLElement | null;
    ref.current?.focus();
    return () => prev?.focus();
  }, [open]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center px-4 pt-[8vh] bg-black/30" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div ref={ref} tabIndex={-1} role="dialog" aria-modal="true" aria-label={t}
        className="fade-in max-h-[84dvh] overflow-y-auto w-full max-w-md bg-surface border border-line rounded-lg shadow-lg outline-none"
        onKeyDown={(event) => {
          if (event.key === "Escape") onClose();
          if (event.key !== "Tab") return;
          const focusable = event.currentTarget.querySelectorAll<HTMLElement>(
            'a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex="0"]',
          );
          const first = focusable[0];
          const last = focusable[focusable.length - 1];
          if (event.shiftKey && (document.activeElement === first || document.activeElement === event.currentTarget)) {
            event.preventDefault();
            last?.focus();
          } else if (!event.shiftKey && document.activeElement === last) {
            event.preventDefault();
            first?.focus();
          }
        }}>
        <div className="flex items-center justify-between px-4 py-3 border-b border-line">
          <h2 className="text-[14px] font-semibold">{t}</h2>
          <button onClick={onClose} aria-label="Close" className="text-muted hover:text-ink"><X className="size-4" /></button>
        </div>
        <div className="p-4">{children}</div>
      </div>
    </div>
  );
}

export function Tabs({ tabs, value, onChange }: { tabs: { id: string; label: string; count?: number }[]; value: string; onChange: (id: string) => void }) {
  return (
    <div role="tablist" className="flex gap-1 border-b border-line mb-4 overflow-x-auto">
      {tabs.map((t) => (
        <button
          key={t.id} role="tab" aria-selected={value === t.id} onClick={() => onChange(t.id)}
          className={cn("px-3 py-2 text-[13px] border-b-2 -mb-px whitespace-nowrap", value === t.id ? "border-primary text-ink font-medium" : "border-transparent text-muted hover:text-ink")}
        >
          {t.label}{t.count !== undefined && <span className="ml-1.5 text-xs text-muted">{t.count}</span>}
        </button>
      ))}
    </div>
  );
}

export function Mono({ children }: { children: ReactNode }) { return <span className="font-mono text-[12px]">{children}</span>; }
