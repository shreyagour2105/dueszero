import Link from "next/link";

export function Logo({ href = "/", light = false }: { href?: string; light?: boolean }) {
  return (
    <Link href={href} className="inline-flex items-center gap-2 font-semibold tracking-tight" aria-label="DuesZero home">
      <span className="grid place-items-center size-6 rounded-[5px] bg-primary text-accent text-[13px] font-bold leading-none">0</span>
      <span className={light ? "text-white" : "text-ink"}>DuesZero</span>
    </Link>
  );
}
