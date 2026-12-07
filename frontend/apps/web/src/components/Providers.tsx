'use client';

import React, { useEffect, useState } from 'react';
import { QueryClientProvider } from '@tanstack/react-query';
import { createInsyteQueryClient, QUERY_KEYS } from '@insyte/api-client';
import { ReconnectBanner } from '@insyte/ui';

export function Providers({
  children,
  isProvisionalMock = false,
}: {
  children: React.ReactNode;
  isProvisionalMock?: boolean;
}) {
  const [queryClient] = useState(() => createInsyteQueryClient());
  const [needsSync, setNeedsSync] = useState(false);
  const [syncing, setSyncing] = useState(false);

  useEffect(() => {
    const handleOffline = () => setNeedsSync(true);
    const handleOnline = async () => {
      setNeedsSync(true);
      setSyncing(true);
      try {
        await queryClient.invalidateQueries({ queryKey: QUERY_KEYS.progression });
        setNeedsSync(false);
      } finally {
        setSyncing(false);
      }
    };

    window.addEventListener('offline', handleOffline);
    window.addEventListener('online', handleOnline);
    return () => {
      window.removeEventListener('offline', handleOffline);
      window.removeEventListener('online', handleOnline);
    };
  }, [queryClient]);

  const handleManualSync = async () => {
    setSyncing(true);
    try {
      await queryClient.invalidateQueries();
      setNeedsSync(false);
    } finally {
      setSyncing(false);
    }
  };

  return (
    <QueryClientProvider client={queryClient}>
      {process.env.NODE_ENV !== 'production' &&
      process.env.INSYTE_USER_TEST !== 'true' &&
      isProvisionalMock ? (
        <div
          role="status"
          className="border-b border-amber-400 bg-amber-100 px-4 py-2 text-center text-xs font-semibold text-amber-950"
        >
          PROVISIONAL MOCK MODE — Responses are simulated; not backend authoritative.
        </div>
      ) : null}
      <div className="mx-auto max-w-5xl px-4 pt-3">
        <ReconnectBanner
          visible={needsSync}
          onReconnect={handleManualSync}
          reconnecting={syncing}
        />
      </div>
      {children}
    </QueryClientProvider>
  );
}
