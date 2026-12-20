"use client";

import { useRouter } from "next/navigation";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { API_BASE, api, ApiError, session, type User } from "@/lib/api";
import { waitForAuthReady, type ReadinessIssue } from "@/lib/auth-readiness";
import { Button, Field, Input, Notice } from "@/components/ui";

export function AuthForm({ mode }: { mode: "login" | "signup" }) {
  const router = useRouter();
  const [v, setV] = useState({ email: "", password: "", name: "", business: "" });
  const [errs, setErrs] = useState<Record<string, string>>({});
  const [formErr, setFormErr] = useState("");
  const [busy, setBusy] = useState(false);

  const [readiness, setReadiness] = useState<"checking" | "ready" | "failed">("checking");
  const [issue, setIssue] = useState<ReadinessIssue>("starting");
  const active = useRef<{ controller: AbortController; promise: Promise<void> } | null>(null);
  const submitting = useRef(false);
  const mounted = useRef(false);
  const checkReady = useCallback(() => {
    if (active.current) return active.current.promise;
    const controller = new AbortController();
    setReadiness("checking");
    setIssue("starting");
    const promise = waitForAuthReady(API_BASE.replace(/\/api\/v1$/, "") + "/ready", controller.signal, setIssue)
      .then(() => { if (!controller.signal.aborted) setReadiness("ready"); })
      .catch((error: unknown) => { if (!controller.signal.aborted) setReadiness("failed"); throw error; })
      .finally(() => { if (active.current?.controller === controller) active.current = null; });
    active.current = { controller, promise };
    return promise;
  }, []);
  useEffect(() => {
    mounted.current = true;
    const timer = setTimeout(() => { void checkReady().catch(() => {}); }, 0);
    return () => { mounted.current = false; clearTimeout(timer); active.current?.controller.abort(); active.current = null; };
  }, [checkReady]);

  function validate() {
    const e: Record<string, string> = {};
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(v.email)) e.email = "Enter a valid email address.";
    if (v.password.length < 8) e.password = "Use at least 8 characters.";
    if (mode === "signup" && !v.business.trim()) e.business = "Enter your business name.";
    setErrs(e);
    return Object.keys(e).length === 0;
  }

  async function submit(ev: React.FormEvent) {
    ev.preventDefault();
    if (submitting.current) return;
    setFormErr("");
    if (!validate()) return;
    submitting.current = true;
    setBusy(true);
    try {
      await checkReady();
      if (!mounted.current) return;
      const r = await api.post<{ token: string; user: User }>(mode === "login" ? "/auth/login" : "/auth/register",
        mode === "login" ? { email: v.email, password: v.password } : v);
      if (!mounted.current) return;
      session.set(r.token, r.user);
      router.replace("/dashboard");
    } catch (e) {
      if (!mounted.current) return;
      if (e instanceof ApiError && e.status === 0) {
        setFormErr(mode === "signup" ? "Registration response was not received. Your account may have been created. Try signing in before submitting again." : e.message);
      } else if (e instanceof ApiError && e.status === 503) {
        setFormErr("The database or workspace server is temporarily unavailable. Please try again shortly.");
      } else {
        setFormErr(e instanceof Error ? e.message : "Authentication failed.");
      }
    } finally {
      submitting.current = false;
      if (mounted.current) setBusy(false);
    }
  }

  const set = (k: keyof typeof v) => (e: React.ChangeEvent<HTMLInputElement>) => setV({ ...v, [k]: e.target.value });
  return (
    <form onSubmit={submit} noValidate className="space-y-4">
      <div>
        <h1 className="text-[22px] font-semibold tracking-tight">{mode === "login" ? "Sign in" : "Create your workspace"}</h1>
        <p className="text-[13px] text-muted mt-1">{mode === "login" ? "Welcome back." : "Your data stays in an isolated workspace."}</p>
      </div>
      {readiness === "checking" && <div role="status"><Notice>Starting secure workspace server...{issue === "database" ? " Waiting for the database." : issue === "network" ? " Reconnecting to the server." : ""} You can enter your details while we connect.</Notice></div>}
      {readiness === "failed" && <Notice tone="warn">{issue === "database" ? "Database is not ready." : issue === "network" ? "Cannot reach the server." : "Workspace server is unavailable."} Submit to retry the connection.</Notice>}
      {formErr && <Notice tone="bad">{formErr}</Notice>}
      {mode === "signup" && (
        <>
          <Field label="Your name">{(id) => <Input id={id} value={v.name} disabled={busy} onChange={set("name")} autoComplete="name" />}</Field>
          <Field label="Business name" error={errs.business}>{(id) => <Input id={id} value={v.business} disabled={busy} onChange={set("business")} autoComplete="organization" aria-invalid={!!errs.business} />}</Field>
        </>
      )}
      <Field label="Work email" error={errs.email}>{(id) => <Input id={id} type="email" value={v.email} disabled={busy} onChange={set("email")} autoComplete="email" aria-invalid={!!errs.email} />}</Field>
      <Field label="Password" error={errs.password} hint={mode === "signup" ? "At least 8 characters." : undefined}>
        {(id) => <Input id={id} type="password" value={v.password} disabled={busy} onChange={set("password")} autoComplete={mode === "login" ? "current-password" : "new-password"} aria-invalid={!!errs.password} />}
      </Field>
      <Button type="submit" variant="primary" loading={busy} className="w-full h-9">{mode === "login" ? "Sign in" : "Create workspace"}</Button>
      <p className="text-[13px] text-muted text-center">
        {mode === "login" ? <>New to DuesZero? <Link href="/signup" className="text-primary underline underline-offset-2">Create a workspace</Link></>
          : <>Already registered? <Link href="/login" className="text-primary underline underline-offset-2">Sign in</Link></>}
      </p>
    </form>
  );
}
