'use client';

import React, { useMemo, useState } from 'react';
import { useRouter } from 'next/navigation';
import { UnavailableState } from '@insyte/ui';
import { Providers } from '@/components/Providers';
import { getApiAdapter } from '@/lib/adapter';
import { getSupabaseClient, isSupabaseConfigured } from '@/lib/supabase-auth';

export default function AuthPage() {
  const adapter = useMemo(() => getApiAdapter(), []);
  const router = useRouter();
  const configured = isSupabaseConfigured();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const client = getSupabaseClient();
    if (!client) return;
    setPending(true);
    setError(null);
    try {
      const { error: authError } = await client.auth.signInWithPassword({ email, password });
      if (authError) {
        setError(authError.message);
      } else {
        router.push('/');
      }
    } finally {
      setPending(false);
    }
  };

  return (
    <Providers isProvisionalMock={adapter.isProvisionalMock}>
      <main className="mx-auto max-w-md p-4">
        {!configured ? (
          <UnavailableState
            title="Authentication not configured"
            message="Set NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY to enable Supabase sign-in."
          />
        ) : (
          <form
            onSubmit={(e) => void handleSubmit(e)}
            className="space-y-4 rounded-xl border border-slate-300 bg-white p-6 text-slate-900 shadow-sm"
          >
            <h1 className="text-xl font-bold">Sign in to Insyte</h1>
            <div className="space-y-1">
              <label htmlFor="auth-email" className="block text-xs font-semibold">
                Email
              </label>
              <input
                id="auth-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="min-h-[44px] w-full rounded-md border border-slate-400 px-3 py-2 text-sm"
              />
            </div>
            <div className="space-y-1">
              <label htmlFor="auth-password" className="block text-xs font-semibold">
                Password
              </label>
              <input
                id="auth-password"
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="min-h-[44px] w-full rounded-md border border-slate-400 px-3 py-2 text-sm"
              />
            </div>
            {error ? (
              <p role="alert" className="text-xs font-semibold text-red-900">
                {error}
              </p>
            ) : null}
            <button
              type="submit"
              disabled={pending}
              className="inline-flex min-h-[44px] min-w-[44px] w-full items-center justify-center rounded-md bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-60"
            >
              {pending ? 'Signing in…' : 'Sign in'}
            </button>
          </form>
        )}
      </main>
    </Providers>
  );
}
