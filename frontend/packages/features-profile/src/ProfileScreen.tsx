import React from 'react';
import {
  parseProgressionState,
  type ProfileData,
  type ProgressionState,
} from '@insyte/api-client';
import { UnavailableState } from '@insyte/ui';

export interface ProfileScreenProps {
  readonly profile: ProfileData;
  readonly progressionState: string;
  readonly onRetry?: () => void;
}

const STATE_LABELS: Record<ProgressionState, string> = {
  not_started: 'Not Started',
  tutorial_in_progress: 'Tutorial In Progress',
  tutorial_completed: 'Tutorial Completed',
  assessment_available: 'Assessment Available',
  assessment_in_progress: 'Assessment In Progress',
  graduated: 'Graduated',
};

export function ProfileScreen({
  profile,
  progressionState,
  onRetry,
}: ProfileScreenProps) {
  const parsed = parseProgressionState(progressionState);
  if (parsed.status === 'unknown') {
    return (
      <UnavailableState
        message={`Unrecognized progression state "${String(parsed.raw)}". Profile status unavailable.`}
        {...(onRetry ? { onRetry } : {})}
      />
    );
  }

  return (
    <section
      aria-label="Learner Profile"
      className="space-y-6 rounded-xl border border-slate-300 bg-white p-5 text-slate-900 shadow-sm sm:p-6"
    >
      <header className="flex flex-wrap items-center gap-4 border-b border-slate-200 pb-4">
        {profile.photoUrl ? (
          <img
            src={profile.photoUrl}
            alt={`${profile.name ?? 'Learner'} profile photo`}
            className="h-14 w-14 rounded-full border border-slate-300 object-cover"
          />
        ) : (
          <div
            aria-hidden="true"
            className="flex h-14 w-14 items-center justify-center rounded-full border border-slate-400 bg-slate-100 text-lg font-bold text-slate-900"
          >
            {(profile.name ?? 'L').slice(0, 1).toUpperCase()}
          </div>
        )}
        <div className="space-y-0.5">
          <h1 className="text-2xl font-bold">{profile.name ?? 'Learner'}</h1>
          {profile.email ? (
            <p className="text-sm text-slate-700">{profile.email}</p>
          ) : (
            <p className="text-xs text-slate-700">ID: {profile.id}</p>
          )}
        </div>
      </header>

      <dl className="grid grid-cols-2 gap-4 rounded-lg border border-slate-200 bg-slate-50 p-4 text-sm sm:grid-cols-4">
        <div>
          <dt className="text-xs text-slate-700">Progression State</dt>
          <dd data-testid="profile-progression-state" className="font-semibold">
            {STATE_LABELS[parsed.state]}
          </dd>
        </div>
        <div>
          <dt className="text-xs text-slate-700">XP Balance</dt>
          <dd data-testid="profile-xp-balance" className="font-semibold">
            {profile.xpBalance}
          </dd>
        </div>
        <div>
          <dt className="text-xs text-slate-700">Tutorial Progress</dt>
          <dd data-testid="profile-tutorial-progress" className="font-semibold">
            {profile.completedStagesCount} / {profile.totalStages} stages
          </dd>
        </div>
        <div>
          <dt className="text-xs text-slate-700">Best Assessment Score</dt>
          <dd data-testid="profile-best-score" className="font-semibold">
            {profile.bestAssessmentScore ?? '—'}
          </dd>
        </div>
      </dl>

      <div className="grid gap-4 sm:grid-cols-2">
        <div
          role="status"
          aria-live="polite"
          className="rounded-lg border border-slate-200 bg-slate-50 p-4 text-sm"
        >
          <p className="text-xs font-semibold uppercase text-slate-700">Graduation State</p>
          <p data-testid="profile-graduated" className="mt-1 flex items-center gap-1.5 font-bold">
            <span aria-hidden="true">{profile.graduated ? '✓' : '○'}</span>
            <span>{profile.graduated ? 'Graduated' : 'Not Graduated'}</span>
          </p>
        </div>

        <div
          role="status"
          aria-live="polite"
          className="rounded-lg border border-slate-200 bg-slate-50 p-4 text-sm"
        >
          <p className="text-xs font-semibold uppercase text-slate-700">Badge</p>
          <p data-testid="profile-badge" className="mt-1 flex items-center gap-1.5 font-bold">
            <span aria-hidden="true">{profile.badgeUnlocked ? '★' : '🔒'}</span>
            <span>
              {profile.badgeName} — {profile.badgeUnlocked ? 'Unlocked' : 'Locked'}
            </span>
          </p>
        </div>
      </div>
    </section>
  );
}
