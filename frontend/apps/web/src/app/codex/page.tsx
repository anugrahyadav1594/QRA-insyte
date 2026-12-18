'use client';

import React, { useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { QUERY_KEYS } from '@insyte/api-client';
import { CodexScreen } from '@insyte/features-codex';
import { EmptyState, ErrorState, LoadingState } from '@insyte/ui';
import { Providers } from '@/components/Providers';
import { getApiAdapter } from '@/lib/adapter';

function CodexPageContent() {
  const adapter = useMemo(() => getApiAdapter(), []);
  const { data, isLoading, isError, error, refetch, isFetching } = useQuery({
    queryKey: QUERY_KEYS.codex,
    queryFn: () => adapter.getCodex(),
  });

  if (isLoading) return <LoadingState label="Loading Codex…" />;
  if (isError) {
    return (
      <ErrorState
        message={error instanceof Error ? error.message : 'Unable to load Codex.'}
        onRetry={() => void refetch()}
        retryDisabled={isFetching}
      />
    );
  }
  if (!data) {
    return <EmptyState title="No Codex entry" description="Server returned an empty Codex." />;
  }

  return <CodexScreen entry={data} />;
}

export default function CodexPage() {
  const adapter = useMemo(() => getApiAdapter(), []);

  return (
    <Providers isProvisionalMock={adapter.isProvisionalMock}>
      <main className="mx-auto max-w-6xl p-4">
        <CodexPageContent />
      </main>
    </Providers>
  );
}
