import type { ProgressionState } from '@insyte/api-client';

export interface StageOutlineItem {
  readonly number: number;
  readonly title: string;
  readonly placeholderSummary: string;
}

export const LEVEL_1_STAGES: readonly StageOutlineItem[] = [
  {
    number: 1,
    title: 'Understand a Candle',
    placeholderSummary: '[PLACEHOLDER-COPY: stage 1 summary]',
  },
  {
    number: 2,
    title: 'Read Market Structure',
    placeholderSummary: '[PLACEHOLDER-COPY: stage 2 summary]',
  },
  {
    number: 3,
    title: 'Find Important Price Levels',
    placeholderSummary: '[PLACEHOLDER-COPY: stage 3 summary]',
  },
  {
    number: 4,
    title: 'Understand Breakouts',
    placeholderSummary: '[PLACEHOLDER-COPY: stage 4 summary]',
  },
  {
    number: 5,
    title: 'Plan Risk Before a Trade',
    placeholderSummary: '[PLACEHOLDER-COPY: stage 5 summary]',
  },
  {
    number: 6,
    title: 'First Market Challenge',
    placeholderSummary: '[PLACEHOLDER-COPY: stage 6 summary]',
  },
];

export const LEVEL_1_ESTIMATE = '20–30 minutes';
export const LEVEL_1_OBJECTIVE_COPY = '[PLACEHOLDER-COPY: level 1 objective]';

export const PROGRESSION_STATE_META: Record<
  ProgressionState,
  { readonly label: string; readonly tag: string }
> = {
  not_started: { label: 'Not Started', tag: '[NEW]' },
  tutorial_in_progress: { label: 'Tutorial In Progress', tag: '[IN PROGRESS]' },
  tutorial_completed: { label: 'Tutorial Completed', tag: '[COMPLETE]' },
  assessment_available: { label: 'Assessment Available', tag: '[READY]' },
  assessment_in_progress: { label: 'Assessment In Progress', tag: '[ACTIVE]' },
  graduated: { label: 'Graduated', tag: '[GRADUATED]' },
};
