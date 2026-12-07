'use client';

import React, { createContext, useContext, useEffect, useState } from 'react';
import { QueryClientProvider } from '@tanstack/react-query';
import { createInsyteQueryClient } from '@insyte/api-client';
import { ReconnectBanner } from '@insyte/ui';

/**
 * Tracks authoritative server-refresh cycles so unsubmitted local drafts
 * can be replaced when reconnect refreshes state from the server.
 */
const ReconnectRevisionContext = createContext<number>(0);

export function useReconnectRevision(): number {
  return useContext(ReconnectRevisionContext);
}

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
  const [refreshedNotice, setRefreshedNotice] = useState(false);
  const [reconnectRevision, setReconnectRevision] = useState(0);

  useEffect(() => {
    const refreshFromServer = async () => {
      setSyncing(true);
      try {
        await queryClient.invalidateQueries();
        setNeedsSync(false);
        setRefreshedNotice(true);
        setReconnectRevision((prev) => prev + 1);
      } finally {
        setSyncing(false);
      }
    };

    const handleOffline = () => {
      setNeedsSync(true);
      setRefreshedNotice(false);
    };
    const handleOnline = () => {
      void refreshFromServer();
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
      setRefreshedNotice(true);
      setReconnectRevision((prev) => prev + 1);
    } finally {
      setSyncing(false);
    }
  };

  return (
    <QueryClientProvider client={queryClient}>
      <ReconnectRevisionContext.Provider value={reconnectRevision}>
        {process.env.NODE_ENV === 'development' &&
        process.env.NEXT_PUBLIC_USE_MOCKS === 'true' &&
        isProvisionalMock ? (
          <div
            role="status"
            className="border-b border-amber-400 bg-amber-100 px-4 py-2 text-center text-xs font-semibold text-amber-950"
          >
            PROVISIONAL MOCK MODE — Responses are simulated; not backend authoritative.
          </div>
        ) : null}
        <div className="mx-auto max-w-6xl px-4 pt-3">
          <ReconnectBanner
            visible={needsSync}
            refreshedNotice={refreshedNotice}
            onReconnect={handleManualSync}
            onDismiss={() => setRefreshedNotice(false)}
            reconnecting={syncing}
          />
        </div>
        {children}
      </ReconnectRevisionContext.Provider>
    </QueryClientProvider>
  );
}
