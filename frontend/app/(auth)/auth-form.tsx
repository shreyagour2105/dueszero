"use client";

import { useRouter } from "next/navigation";
import Link from "next/link";
import { useState } from "react";
import { api, ApiError, session, type User } from "@/lib/api";
import { Button, Field, Input, Notice } from "@/components/ui";

export function AuthForm({ mode }: { mode: "login" | "signup" }) {
  const router = useRouter();
  const [v, setV] = useState({ email: "", password: "", name: "", business: "" });
  const [errs, setErrs] = useState<Record<string, string>>({});
  const [formErr, setFormErr] = useState("");
  const [busy, setBusy] = useState(false);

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
    setFormErr("");
    if (!validate()) return;
    setBusy(true);
    try {
      const r = await api.post<{ token: string; user: User }>(mode === "login" ? "/auth/login" : "/auth/register",
        mode === "login" ? { email: v.email, password: v.password } : v);
      session.set(r.token, r.user);
      router.replace("/dashboard");
    } catch (e) {
      setFormErr((e as ApiError).message);
    } finally {
      setBusy(false);
    }
  }

  const set = (k: keyof typeof v) => (e: React.ChangeEvent<HTMLInputElement>) => setV({ ...v, [k]: e.target.value });
  return (
    <form onSubmit={submit} noValidate className="space-y-4">
      <div>
        <h1 className="text-[22px] font-semibold tracking-tight">{mode === "login" ? "Sign in" : "Create your workspace"}</h1>
        <p className="text-[13px] text-muted mt-1">{mode === "login" ? "Welcome back." : "Your data stays in an isolated workspace."}</p>
      </div>
      {formErr && <Notice tone="bad">{formErr}</Notice>}
      {mode === "signup" && (
        <>
          <Field label="Your name">{(id) => <Input id={id} value={v.name} onChange={set("name")} autoComplete="name" />}</Field>
          <Field label="Business name" error={errs.business}>{(id) => <Input id={id} value={v.business} onChange={set("business")} autoComplete="organization" aria-invalid={!!errs.business} />}</Field>
        </>
      )}
      <Field label="Work email" error={errs.email}>{(id) => <Input id={id} type="email" value={v.email} onChange={set("email")} autoComplete="email" aria-invalid={!!errs.email} />}</Field>
      <Field label="Password" error={errs.password} hint={mode === "signup" ? "At least 8 characters." : undefined}>
        {(id) => <Input id={id} type="password" value={v.password} onChange={set("password")} autoComplete={mode === "login" ? "current-password" : "new-password"} aria-invalid={!!errs.password} />}
      </Field>
      <Button type="submit" variant="primary" loading={busy} className="w-full h-9">{mode === "login" ? "Sign in" : "Create workspace"}</Button>
      <p className="text-[13px] text-muted text-center">
        {mode === "login" ? <>New to DuesZero? <Link href="/signup" className="text-primary underline underline-offset-2">Create a workspace</Link></>
          : <>Already registered? <Link href="/login" className="text-primary underline underline-offset-2">Sign in</Link></>}
      </p>
    </form>
  );
}
