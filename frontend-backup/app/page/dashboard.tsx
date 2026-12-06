import { useState, useEffect } from 'react';
import { usePathname, useSearchParams } from 'next/navigation';
import { DashboardCard } from '@/components/DashboardCard';
import { ReceivablesCard } from '@/components/ReceivablesCard';
import { RecoveryCasesCard } from '@/components/RecoveryCasesCard';
import { CommunicationCard } from '@/components/CommunicationCard';

export default function DashboardPage() {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const [selectedTab, setSelectedTab] = useState('receivables');

  useEffect(() => {
    // Initialize dashboard with default view
  }, [pathname]);

  return (
    <div className="min-h-screen bg-gray-50">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <nav className="bg-gray-800 text-white p-6">
          <div className="max-w-7xl mx-auto flex justify-between px-4 sm:px-6 lg:px-8">
            <Link href="/" className="text-xl font-bold text-white">
              DuesZero
            </Link>
            <div className="flex items-center">
              <Link href="/dashboard" className="px-4 py-2 rounded hover:bg-gray-700 transition text-white">
                Dashboard
              </Link>
              <Link href="/receivables" className="px-4 py-2 rounded hover:bg-gray-700 transition text-white">
                Receivables
              </Link>
              <Link href="/cases" className="px-4 py-2 rounded hover:bg-gray-700 transition text-white">
                Cases
              </Link>
              <Link href="/signin" className="px-4 py-2 rounded hover:bg-gray-700 transition text-white">
                Sign In
              </Link>
            </div>
          </div>
        </nav>

        <main className="max-w-7xl mx-auto p-6">
          <h1 className="text-2xl font-bold mb-6">DuesZero - Receivables Overview</h1>

          <div className="flex flex-col md:flex-row gap-6 mb-6">
            <DashboardCard />
            <ReceivablesCard />
            <RecoveryCasesCard />
            <CommunicationCard />
          </div>
        </main>
      </div>
    </div>
  );
}