import React from 'react';
import {
  parseProgressionState,
  type ProfileData,
  type ProgressionState,
} from '@insyte/api-client';
import {
  IconBolt,
  IconCheck,
  IconCircle,
  IconLock,
  IconStar,
  UnavailableState,
} from '@insyte/ui';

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
      className="space-y-6 rounded-3xl border-2 border-b-4 border-slate-200 bg-white p-5 text-slate-900 sm:p-7"
    >
      <header className="flex flex-wrap items-center gap-4 rounded-2xl border-2 border-b-4 border-slate-200 bg-slate-50 p-4">
        {profile.photoUrl ? (
          <img
            src={profile.photoUrl}
            alt={`${profile.name ?? 'Learner'} profile photo`}
            className="h-16 w-16 rounded-full border-2 border-slate-300 object-cover"
          />
        ) : (
          <div
            aria-hidden="true"
            className="flex h-16 w-16 items-center justify-center rounded-full border-2 border-b-4 border-[#075985] bg-[#0369a1] text-xl font-black text-white"
          >
            {(profile.name ?? 'L').slice(0, 1).toUpperCase()}
          </div>
        )}
        <div className="space-y-0.5">
          <h1 className="text-2xl font-extrabold">{profile.name ?? 'Learner'}</h1>
          {profile.email ? (
            <p className="text-sm font-medium text-slate-700">{profile.email}</p>
          ) : (
            <p className="text-xs font-medium text-slate-700">ID: {profile.id}</p>
          )}
        </div>
      </header>

      <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
        <div className="rounded-2xl border-2 border-b-4 border-slate-200 bg-slate-50 p-3.5">
          <dt className="text-xs font-bold uppercase text-slate-700">Progression State</dt>
          <dd data-testid="profile-progression-state" className="mt-1 font-extrabold">
            {STATE_LABELS[parsed.state]}
          </dd>
        </div>
        <div className="rounded-2xl border-2 border-b-4 border-amber-300 bg-amber-50 p-3.5">
          <dt className="text-xs font-bold uppercase text-amber-950">XP Balance</dt>
          <dd
            data-testid="profile-xp-balance"
            className="mt-1 inline-flex items-center gap-1 font-extrabold text-amber-950"
          >
            <IconBolt className="h-4 w-4 shrink-0" />
            <span>{profile.xpBalance}</span>
          </dd>
        </div>
        <div className="rounded-2xl border-2 border-b-4 border-emerald-300 bg-emerald-50 p-3.5">
          <dt className="text-xs font-bold uppercase text-emerald-950">Tutorial Progress</dt>
          <dd
            data-testid="profile-tutorial-progress"
            className="mt-1 font-extrabold text-emerald-950"
          >
            {profile.completedStagesCount} / {profile.totalStages} stages
          </dd>
        </div>
        <div className="rounded-2xl border-2 border-b-4 border-sky-300 bg-sky-50 p-3.5">
          <dt className="text-xs font-bold uppercase text-sky-950">Best Assessment Score</dt>
          <dd data-testid="profile-best-score" className="mt-1 font-extrabold text-sky-950">
            {profile.bestAssessmentScore ?? '—'}
          </dd>
        </div>
      </dl>

      <div className="grid gap-4 sm:grid-cols-2">
        <div
          role="status"
          aria-live="polite"
          className="rounded-2xl border-2 border-b-4 border-slate-200 bg-slate-50 p-4 text-sm"
        >
          <p className="text-xs font-bold uppercase text-slate-700">Graduation State</p>
          <p data-testid="profile-graduated" className="mt-1 flex items-center gap-1.5 font-extrabold">
            {profile.graduated ? (
              <IconCheck className="h-4 w-4 shrink-0 text-emerald-700" />
            ) : (
              <IconCircle className="h-4 w-4 shrink-0 text-slate-500" />
            )}
            <span>{profile.graduated ? 'Graduated' : 'Not Graduated'}</span>
          </p>
        </div>

        <div
          role="status"
          aria-live="polite"
          className={`rounded-2xl border-2 border-b-4 p-4 text-sm ${
            profile.badgeUnlocked
              ? 'border-violet-400 bg-violet-50 text-violet-950'
              : 'border-slate-200 bg-slate-50 text-slate-900'
          }`}
        >
          <p className="text-xs font-bold uppercase">Badge</p>
          <p data-testid="profile-badge" className="mt-1 flex items-center gap-1.5 font-extrabold">
            {profile.badgeUnlocked ? (
              <IconStar className="h-4 w-4 shrink-0 text-violet-700" />
            ) : (
              <IconLock className="h-4 w-4 shrink-0 text-slate-600" />
            )}
            <span>
              {profile.badgeName} — {profile.badgeUnlocked ? 'Unlocked' : 'Locked'}
            </span>
          </p>
        </div>
      </div>
    </section>
  );
}
