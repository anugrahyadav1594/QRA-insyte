'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import React, { useEffect, useState } from 'react';
import { getSupabaseClient, getSupabaseSession, isSupabaseConfigured } from '@/lib/supabase-auth';

const NAV_LINKS = [
  { href: '/', label: 'Level 1' },
  { href: '/tutorial', label: 'Tutorial' },
  { href: '/assessment', label: 'Assessment' },
  { href: '/profile', label: 'Profile' },
  { href: '/codex', label: 'Codex' },
] as const;

export function AppNav() {
  const pathname = usePathname();
  const [signedInEmail, setSignedInEmail] = useState<string | null>(null);
  const configured = isSupabaseConfigured();

  useEffect(() => {
    if (!configured) return;
    const client = getSupabaseClient();
    if (!client) return;

    void getSupabaseSession().then((session) => {
      setSignedInEmail(session?.user.email ?? null);
    });

    const { data: sub } = client.auth.onAuthStateChange((_event, session) => {
      setSignedInEmail(session?.user.email ?? null);
    });

    return () => {
      sub.subscription.unsubscribe();
    };
  }, [configured]);

  const handleSignOut = async () => {
    const client = getSupabaseClient();
    if (client) {
      await client.auth.signOut();
    }
  };

  return (
    <header className="border-b border-slate-300 bg-white">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-2 px-4 py-2">
        <nav aria-label="Primary" className="flex flex-nowrap items-center gap-1 overflow-x-auto">
          {NAV_LINKS.map((item) => {
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={active ? 'page' : undefined}
                className={`inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-md px-3 py-2 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 ${
                  active
                    ? 'bg-slate-900 text-white'
                    : 'text-slate-900 hover:bg-slate-100'
                }`}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>

        {configured ? (
          <div className="flex items-center gap-2 text-xs text-slate-800">
            {signedInEmail ? (
              <>
                <span>{signedInEmail}</span>
                <button
                  type="button"
                  onClick={() => void handleSignOut()}
                  className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-md border border-slate-400 bg-white px-3 py-2 text-xs font-semibold text-slate-900 hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600"
                >
                  Sign out
                </button>
              </>
            ) : (
              <Link
                href="/auth"
                className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-md border border-slate-400 bg-white px-3 py-2 text-xs font-semibold text-slate-900 hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600"
              >
                Sign in
              </Link>
            )}
          </div>
        ) : null}
      </div>
    </header>
  );
}
