import Link from 'next/link';
import React from 'react';

export function AppFooter() {
  return (
    <footer className="mx-auto mt-8 max-w-6xl border-t border-slate-300 px-4 py-4 pb-24 text-xs text-slate-700 lg:pb-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span>Insyte — Educational Chart Simulation</span>
        <Link
          href="/third-party-notices"
          className="inline-flex min-h-[44px] min-w-[44px] items-center rounded px-2 font-semibold text-slate-900 underline hover:text-sky-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600"
        >
          Third-party notices
        </Link>
      </div>
    </footer>
  );
}
