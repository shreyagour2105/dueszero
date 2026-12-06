import { Inter } from 'next/font/google';
import './globals.css';
import Link from 'next/link';

const inter = Inter({ subsets: ['latin'] });

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className={inter.className}>
      <body>
        <nav className="bg-gray-800 text-white p-6">
          <div className="max-w-7xl mx-auto flex justify-between px-4 sm:px-6 lg:px-8">
            <Link href="/" className="text-xl font-bold">
              DuesZero
            </Link>
            <div className="flex items-center">
              <Link href="/dashboard" className="px-4 py-2 rounded hover:bg-gray-700 transition">
                Dashboard
              </Link>
              <Link href="/receivables" className="px-4 py-2 rounded hover:bg-gray-700 transition">
                Receivables
              </Link>
              <Link href="/cases" className="px-4 py-2 rounded hover:bg-gray-700 transition">
                Cases
              </Link>
              <Link href="/signin" className="px-4 py-2 rounded hover:bg-gray-700 transition">
                Sign In
              </Link>
            </div>
          </div>
        </nav>
        <main className="max-w-7xl mx-auto p-6">
          {children}
        </main>
      </body>
    </html>
  );
}