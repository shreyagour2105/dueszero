import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "DuesZero | Autonomous invoice recovery for Indian MSMEs", template: "%s | DuesZero" },
  description: "DuesZero reconciles payments, investigates buyers, and runs policy-bound recovery for overdue invoices, with a full audit trail and owner approval for risky decisions.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="h-full">
      <body className="min-h-full font-sans">{children}</body>
    </html>
  );
}
