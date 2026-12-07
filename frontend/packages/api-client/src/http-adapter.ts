import createClient from 'openapi-fetch';
import {
  InsyteApiError,
  type AssessmentCaseState,
  type AssessmentResult,
  type CodexEntry,
  type InsyteApiAdapter,
  type ProfileData,
  type ProgressionSnapshot,
  type TutorialStageState,
} from './types';

function mapHttpError(status: number, fallbackMessage: string): InsyteApiError {
  if (status === 429) {
    return new InsyteApiError(fallbackMessage, {
      kind: 'rate_limit',
      status,
      retryable: true,
    });
  }
  if (status === 401 || status === 403) {
    return new InsyteApiError(fallbackMessage, {
      kind: 'unauthorized',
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

/**
 * Real HTTP adapter backed by openapi-fetch.
 * Once OPENAPI_SPEC_PATH is generated into ./generated/openapi.ts,
 * `createClient<paths>` binds every endpoint and payload to the OpenAPI spec.
 */
export function createHttpAdapter(baseUrl: string): InsyteApiAdapter {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const client = baseUrl ? createClient<any>({ baseUrl }) : null;

  async function request<T>(path: string, method: 'GET' | 'POST', body?: unknown): Promise<T> {
    if (!client) {
      throw new InsyteApiError('NEXT_PUBLIC_API_BASE_URL is not configured.', {
        kind: 'unavailable',
        retryable: false,
      });
    }
    try {
      const response =
        method === 'GET'
          ? await client.GET(path, {})
          : await client.POST(path, { body });

      if (response.error || !response.response.ok) {
        throw mapHttpError(
          response.response.status,
          `Request to ${path} failed with status ${response.response.status}`,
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
    getProgression: () => request<ProgressionSnapshot>('/api/v1/level1/progression', 'GET'),
    getTutorialState: () => request<TutorialStageState>('/api/v1/level1/tutorial', 'GET'),
    getAssessmentEntry: () =>
      request<ProgressionSnapshot>('/api/v1/level1/assessment/entry', 'GET'),
    startOrResumeAssessment: () =>
      request<AssessmentCaseState>('/api/v1/level1/assessment/attempts', 'POST'),
    requestAssessmentHint: (attemptId: string) =>
      request<AssessmentCaseState>(`/api/v1/level1/assessment/attempts/${attemptId}/hint`, 'POST'),
    submitAssessmentCase: (
      attemptId: string,
      caseIndex: number,
      payload: Record<string, unknown>,
    ) =>
      request<AssessmentCaseState | AssessmentResult>(
        `/api/v1/level1/assessment/attempts/${attemptId}/cases/${caseIndex}`,
        'POST',
        payload,
      ),
    getProfile: () => request<ProfileData>('/api/v1/profile', 'GET'),
    getCodex: () => request<CodexEntry>('/api/v1/codex/market-foundations', 'GET'),
  };
}
