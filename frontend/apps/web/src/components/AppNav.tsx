'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import React, { useEffect, useState } from 'react';
import { IconBook, IconPlay, IconStar, IconTarget, IconUser } from '@insyte/ui';
import { getSupabaseClient, getSupabaseSession, isSupabaseConfigured } from '@/lib/supabase-auth';

const NAV_LINKS = [
  { href: '/', label: 'Level 1', Icon: IconStar },
  { href: '/tutorial', label: 'Tutorial', Icon: IconPlay },
  { href: '/assessment', label: 'Assessment', Icon: IconTarget },
  { href: '/profile', label: 'Profile', Icon: IconUser },
  { href: '/codex', label: 'Codex', Icon: IconBook },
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
    <header className="overflow-x-hidden border-b-2 border-slate-200 bg-white">
      <div className="mx-auto flex max-w-6xl flex-nowrap items-center justify-between gap-2 px-4 py-2">
        <div className="flex min-w-0 flex-1 items-center gap-3">
          <Link
            href="/"
            className="hidden min-h-[44px] items-center gap-2 rounded-xl px-2 text-base font-extrabold tracking-tight text-[#15803d] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 sm:inline-flex"
          >
            <span
              aria-hidden="true"
              className="inline-flex h-8 w-8 items-center justify-center rounded-xl border-b-2 border-[#14532d] bg-[#16a34a] text-sm font-black text-white"
            >
              I
            </span>
            <span>Insyte</span>
          </Link>

          <nav
            aria-label="Primary"
            className="flex min-w-0 flex-1 flex-nowrap items-center gap-1.5 overflow-x-auto"
          >
            {NAV_LINKS.map(({ href, label, Icon }) => {
              const active = pathname === href;
              return (
                <Link
                  key={href}
                  href={href}
                  aria-current={active ? 'page' : undefined}
                  className={`inline-flex min-h-[44px] min-w-[44px] shrink-0 items-center justify-center gap-1.5 rounded-xl border-2 px-3 py-2 text-xs font-bold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 motion-reduce:transition-none ${
                    active
                      ? 'border-sky-600 bg-sky-50 text-sky-950'
                      : 'border-transparent text-slate-800 hover:border-slate-200 hover:bg-slate-100'
                  }`}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  <span>{label}</span>
                </Link>
              );
            })}
          </nav>
        </div>

        {configured ? (
          <div className="flex shrink-0 items-center gap-2 text-xs text-slate-800">
            {signedInEmail ? (
              <>
                <span className="hidden md:inline">{signedInEmail}</span>
                <button
                  type="button"
                  onClick={() => void handleSignOut()}
                  className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-xl border-2 border-b-4 border-slate-300 bg-white px-3 py-2 text-xs font-bold text-slate-900 hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600"
                >
                  Sign out
                </button>
              </>
            ) : (
              <Link
                href="/auth"
                className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-xl border-2 border-b-4 border-[#075985] bg-[#0369a1] px-3.5 py-2 text-xs font-bold text-white hover:bg-[#075985] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600"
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
