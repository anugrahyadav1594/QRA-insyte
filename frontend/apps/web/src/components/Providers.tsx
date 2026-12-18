'use client';

import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { QueryClientProvider } from '@tanstack/react-query';
import { createInsyteQueryClient } from '@insyte/api-client';
import { ReconnectBanner } from '@insyte/ui';
import { AppFooter } from './AppFooter';
import { AppNav } from './AppNav';

export interface ReconnectContextValue {
  reconnectRevision: number;
  reportDraftReplaced: () => void;
}

const ReconnectContext = createContext<ReconnectContextValue>({
  reconnectRevision: 0,
  reportDraftReplaced: () => {},
});

export function useReconnectRevision(): number {
  return useContext(ReconnectContext).reconnectRevision;
}

export function useReconnectContext(): ReconnectContextValue {
  return useContext(ReconnectContext);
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

  const reportDraftReplaced = useCallback(() => {
    setRefreshedNotice(true);
  }, []);

  const refreshFromServer = useCallback(async () => {
    setSyncing(true);
    try {
      await queryClient.refetchQueries({ type: 'active' });
      setNeedsSync(false);
      setReconnectRevision((prev) => prev + 1);
    } finally {
      setSyncing(false);
    }
  }, [queryClient]);

  useEffect(() => {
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
  }, [refreshFromServer]);

  return (
    <QueryClientProvider client={queryClient}>
      <ReconnectContext.Provider value={{ reconnectRevision, reportDraftReplaced }}>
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
        <AppNav />
        <div className="mx-auto max-w-6xl px-4">
          <ReconnectBanner
            visible={needsSync}
            refreshedNotice={refreshedNotice}
            onReconnect={() => void refreshFromServer()}
            onDismiss={() => setRefreshedNotice(false)}
            reconnecting={syncing}
          />
        </div>
        {children}
        <AppFooter />
      </ReconnectContext.Provider>
    </QueryClientProvider>
  );
}
