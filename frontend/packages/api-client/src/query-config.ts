import { QueryClient } from '@tanstack/react-query';

export const QUERY_KEYS = {
  progression: ['insyte', 'progression'] as const,
  tutorial: ['insyte', 'tutorial'] as const,
  assessment: ['insyte', 'assessment'] as const,
  profile: ['insyte', 'profile'] as const,
  codex: ['insyte', 'codex'] as const,
} as const;

/**
 * Authoritative query defaults:
 * - No persisted cache, no localStorage persister
 * - refetchOnWindowFocus and refetchOnReconnect enabled
 * - staleTime: 0 for progression, XP, hint count, Profile, and Codex queries
 * - No optimistic updates for any authoritative field
 */
export const AUTHORITATIVE_QUERY_OPTIONS = {
  staleTime: 0,
  refetchOnWindowFocus: true,
  refetchOnReconnect: true,
  retry: 1,
} as const;

export function createInsyteQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        ...AUTHORITATIVE_QUERY_OPTIONS,
        gcTime: 5 * 60 * 1000,
      },
      mutations: {
        retry: false,
      },
    },
  });
}

/**
 * Refetches authoritative progression, Profile, and Codex state after assessment completion.
 */
export async function refetchAfterAssessmentCompletion(
  queryClient: QueryClient,
): Promise<void> {
  await Promise.all([
    queryClient.invalidateQueries({ queryKey: QUERY_KEYS.progression }),
    queryClient.invalidateQueries({ queryKey: QUERY_KEYS.profile }),
    queryClient.invalidateQueries({ queryKey: QUERY_KEYS.codex }),
  ]);
}
