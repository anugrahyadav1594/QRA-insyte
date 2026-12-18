import createClient from 'openapi-fetch';
import {
  InsyteApiError,
  type AssessmentAdvanceRequest,
  type AssessmentCaseState,
  type AssessmentEntry,
  type AssessmentHintRequest,
  type AssessmentResult,
  type AssessmentSubmitRequest,
  type CodexEntry,
  type InsyteApiAdapter,
  type ProfileData,
  type ProgressionSnapshot,
  type ReplayAdvanceRequest,
  type ReplaySubmitRequest,
  type TutorialStageState,
} from './types';

function parseRetryAfter(header: string | null): number | undefined {
  if (!header) return undefined;
  const parsed = Number(header);
  return Number.isFinite(parsed) && parsed >= 0 ? parsed : undefined;
}

function mapHttpError(
  status: number,
  fallbackMessage: string,
  retryAfterSeconds?: number,
): InsyteApiError {
  if (status === 429) {
    return new InsyteApiError(fallbackMessage, {
      kind: 'rate_limit',
      status,
      retryable: true,
      ...(retryAfterSeconds !== undefined ? { retryAfterSeconds } : {}),
    });
  }
  if (status === 401) {
    return new InsyteApiError(fallbackMessage, {
      kind: 'unauthorized',
      status,
      retryable: false,
    });
  }
  if (status === 403) {
    return new InsyteApiError(fallbackMessage, {
      kind: 'forbidden',
      status,
      retryable: false,
    });
  }
  if (status === 404) {
    return new InsyteApiError(fallbackMessage, {
      kind: 'not_found',
      status,
      retryable: false,
    });
  }
  if (status === 409) {
    return new InsyteApiError(fallbackMessage, {
      kind: 'conflict',
      status,
      retryable: true,
    });
  }
  if (status === 413) {
    return new InsyteApiError(fallbackMessage, {
      kind: 'payload_too_large',
      status,
      retryable: false,
    });
  }
  if (status === 400 || status === 422) {
    return new InsyteApiError(fallbackMessage, {
      kind: 'validation',
      status,
      retryable: false,
    });
  }
  if (status === 503) {
    return new InsyteApiError(fallbackMessage, {
      kind: 'unavailable',
      status,
      retryable: true,
    });
  }
  if (status >= 500) {
    return new InsyteApiError(fallbackMessage, {
      kind: 'server',
      status,
      retryable: true,
    });
  }
  return new InsyteApiError(fallbackMessage, {
    kind: 'unavailable',
    status,
    retryable: true,
  });
}

export type AccessTokenProvider = () => Promise<string | null>;

/**
 * Real HTTP adapter backed by openapi-fetch, aligned to backend/FRONTEND_INTEGRATION.md.
 * Attaches Authorization: Bearer <token> and Content-Type: application/json.
 */
export function createHttpAdapter(
  baseUrl: string,
  getAccessToken?: AccessTokenProvider,
): InsyteApiAdapter {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const client = baseUrl ? createClient<any>({ baseUrl }) : null;

  async function request<T>(path: string, method: 'GET' | 'POST', body?: unknown): Promise<T> {
    if (!client) {
      throw new InsyteApiError('NEXT_PUBLIC_API_BASE_URL is not configured.', {
        kind: 'unavailable',
        retryable: false,
      });
    }

    const headers: Record<string, string> = {};
    if (getAccessToken) {
      const token = await getAccessToken();
      if (token) {
        headers.Authorization = `Bearer ${token}`;
      }
    }
    if (method === 'POST') {
      headers['Content-Type'] = 'application/json';
    }

    try {
      const response =
        method === 'GET'
          ? await client.GET(path, { headers })
          : await client.POST(path, { headers, body: body ?? {} });

      if (response.error || !response.response.ok) {
        const detail =
          typeof response.error === 'object' &&
          response.error !== null &&
          'detail' in response.error
            ? String((response.error as { detail: unknown }).detail)
            : `Request to ${path} failed with status ${response.response.status}`;

        throw mapHttpError(
          response.response.status,
          detail,
          parseRetryAfter(response.response.headers.get('Retry-After')),
        );
      }
      return response.data as T;
    } catch (err) {
      if (err instanceof InsyteApiError) throw err;
      throw new InsyteApiError('Network error while contacting backend.', {
        kind: 'network',
        retryable: true,
      });
    }
  }

  return {
    isProvisionalMock: false,
    getAuthMe: () => request<{ readonly id: string }>('/api/v1/auth/me', 'GET'),
    getProgression: () => request<ProgressionSnapshot>('/api/v1/level1/progression', 'GET'),
    startTutorial: () =>
      request<ProgressionSnapshot>('/api/v1/level1/tutorial/start', 'POST', {}),
    startOrResumeReplay: () =>
      request<TutorialStageState>('/api/v1/level1/tutorial/replay/start', 'POST', {}),
    getTutorialState: () => request<TutorialStageState>('/api/v1/level1/tutorial', 'GET'),
    submitReplayCheckpoint: (replayId: string, body: ReplaySubmitRequest) =>
      request<TutorialStageState>(
        `/api/v1/level1/tutorial/replay/${replayId}/submit`,
        'POST',
        body,
      ),
    advanceReplay: (replayId: string, body: ReplayAdvanceRequest) =>
      request<TutorialStageState>(
        `/api/v1/level1/tutorial/replay/${replayId}/advance`,
        'POST',
        body,
      ),
    getAssessmentEntry: () =>
      request<AssessmentEntry>('/api/v1/level1/assessment/entry', 'GET'),
    startOrResumeAssessment: (retryFromAttemptId?: string | null) =>
      request<AssessmentCaseState>('/api/v1/level1/assessment/attempts', 'POST', {
        ...(retryFromAttemptId ? { retryFromAttemptId } : {}),
      }),
    getCurrentAssessment: () =>
      request<AssessmentCaseState>('/api/v1/level1/assessment/attempts/current', 'GET'),
    getAssessmentAttempt: (attemptId: string) =>
      request<AssessmentCaseState>(`/api/v1/level1/assessment/attempts/${attemptId}`, 'GET'),
    submitAssessmentQuestion: (attemptId: string, body: AssessmentSubmitRequest) =>
      request<AssessmentCaseState>(
        `/api/v1/level1/assessment/attempts/${attemptId}/questions`,
        'POST',
        body,
      ),
    requestAssessmentHint: (attemptId: string, body: AssessmentHintRequest) =>
      request<AssessmentCaseState>(
        `/api/v1/level1/assessment/attempts/${attemptId}/hint`,
        'POST',
        body,
      ),
    advanceAssessment: (attemptId: string, body: AssessmentAdvanceRequest) =>
      request<AssessmentCaseState>(
        `/api/v1/level1/assessment/attempts/${attemptId}/advance`,
        'POST',
        body,
      ),
    evaluateAssessment: (attemptId: string, position: string) =>
      request<AssessmentCaseState>(
        `/api/v1/level1/assessment/attempts/${attemptId}/evaluate`,
        'POST',
        { position },
      ),
    getAssessmentResult: (attemptId: string) =>
      request<AssessmentResult>(`/api/v1/level1/assessment/attempts/${attemptId}/result`, 'GET'),
    getProfile: () => request<ProfileData>('/api/v1/profile', 'GET'),
    getCodex: () => request<CodexEntry>('/api/v1/codex/market-foundations', 'GET'),
  };
}
