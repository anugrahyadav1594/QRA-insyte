'use client';

import React, { useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { QUERY_KEYS } from '@insyte/api-client';
import { ProfileScreen } from '@insyte/features-profile';
import { EmptyState, ErrorState, LoadingState } from '@insyte/ui';
import { Providers } from '@/components/Providers';
import { getApiAdapter } from '@/lib/adapter';

function ProfilePageContent() {
  const adapter = useMemo(() => getApiAdapter(), []);
  const { data, isLoading, isError, error, refetch, isFetching } = useQuery({
    queryKey: QUERY_KEYS.profile,
    queryFn: () => adapter.getProfile(),
  });

  if (isLoading) return <LoadingState label="Loading learner profile…" />;
  if (isError) {
    return (
      <ErrorState
        message={error instanceof Error ? error.message : 'Unable to load profile.'}
        onRetry={() => void refetch()}
        retryDisabled={isFetching}
      />
    );
  }
  if (!data) {
    return <EmptyState title="No profile found" description="Server returned an empty profile." />;
  }

  return (
    <ProfileScreen
      profile={data}
      progressionState={data.state}
      onRetry={() => void refetch()}
    />
  );
}

export default function ProfilePage() {
  const adapter = useMemo(() => getApiAdapter(), []);

  return (
    <Providers isProvisionalMock={adapter.isProvisionalMock}>
      <main className="mx-auto max-w-6xl p-4">
        <ProfilePageContent />
      </main>
    </Providers>
  );
}
