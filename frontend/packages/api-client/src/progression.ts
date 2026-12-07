import { PROGRESSION_STATES, type ProgressionSnapshot, type ProgressionState } from './types';

const PROGRESSION_SET = new Set<string>(PROGRESSION_STATES);

export type ParsedProgressionState =
  | { readonly status: 'known'; readonly state: ProgressionState }
  | { readonly status: 'unknown'; readonly raw: unknown };

/**
 * Validates the backend-provided progression state string.
 * Unknown or unexpected values never default to unlocked; callers must render "unavailable".
 */
export function parseProgressionState(raw: unknown): ParsedProgressionState {
  if (typeof raw === 'string' && PROGRESSION_SET.has(raw)) {
    return { status: 'known', state: raw as ProgressionState };
  }
  return { status: 'unknown', raw };
}

/**
 * Isolated Assessment entry gate.
 * Until Open Question #1 (tutorial_completed vs assessment_available) is resolved,
 * this gates Assessment entry on ONE backend-provided field (`assessmentEligible`)
 * and rejects unknown progression states.
 */
export function canEnterAssessment(
  snapshot: ProgressionSnapshot | null | undefined,
): boolean {
  if (!snapshot) return false;
  const parsed = parseProgressionState(snapshot.state);
  if (parsed.status === 'unknown') return false;
  return snapshot.assessmentEligible === true;
}

export function isUnavailableProgression(
  snapshot: ProgressionSnapshot | null | undefined,
): boolean {
  if (!snapshot) return true;
  return parseProgressionState(snapshot.state).status === 'unknown';
}
