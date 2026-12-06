import { Logo } from "@/components/logo";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen grid lg:grid-cols-[1fr_1.1fr]">
      <main className="flex flex-col px-6 py-6">
        <Logo />
        <div className="flex-1 grid place-items-center">
          <div className="w-full max-w-sm">{children}</div>
        </div>
      </main>
      <aside className="hidden lg:flex bg-primary text-white p-12 flex-col justify-end" aria-hidden>
        <p className="text-[22px] font-semibold tracking-tight max-w-sm">Recovery that runs inside your policy and stops where you tell it to.</p>
        <p className="mt-3 text-[13px] text-white/60 max-w-sm">Every action is authorised, logged and reproducible in the evidence report.</p>
      </aside>
    </div>
  );
}
