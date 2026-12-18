import React from 'react';
import { IconLock, IconStar } from '@insyte/ui';
import type { CodexEntry } from '@insyte/api-client';

export interface CodexScreenProps {
  readonly entry: CodexEntry;
}

export function CodexScreen({ entry }: CodexScreenProps) {
  return (
    <section
      aria-label="Codex"
      className="space-y-5 rounded-3xl border-2 border-b-4 border-slate-200 bg-white p-5 text-slate-900 sm:p-7"
    >
      <header className="space-y-1.5 rounded-2xl border-2 border-b-4 border-violet-800 bg-violet-700 p-5 text-white">
        <p className="text-xs font-extrabold uppercase tracking-wider text-violet-100">
          Level 1 Codex
        </p>
        <h1 className="text-2xl font-extrabold sm:text-3xl">{entry.title}</h1>
      </header>

      <div
        role="status"
        aria-live="polite"
        className={`flex items-center gap-2 rounded-2xl border-2 border-b-4 p-4 text-sm font-bold ${
          entry.unlocked
            ? 'border-violet-400 bg-violet-50 text-violet-950'
            : 'border-slate-300 bg-slate-50 text-slate-900'
        }`}
      >
        {entry.unlocked ? (
          <IconStar className="h-4 w-4 shrink-0 text-violet-700" />
        ) : (
          <IconLock className="h-4 w-4 shrink-0 text-slate-600" />
        )}
        <span>
          {entry.unlocked
            ? `Unlocked — ${entry.badgeName}`
            : 'Locked — Graduate Level 1 Assessment to unlock Market Foundations.'}
        </span>
      </div>

      {entry.unlocked ? (
        entry.contentAvailable ? (
          <article className="space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-4 text-sm text-slate-800">
            <h2 className="text-base font-semibold text-slate-900">{entry.title}</h2>
            {entry.summary ? <p className="font-medium">{entry.summary}</p> : null}
            <p>{entry.content ?? '[PLACEHOLDER-COPY: Market Foundations codex entry]'}</p>
          </article>
        ) : (
          <div
            role="status"
            className="rounded-lg border border-amber-400 bg-amber-50 p-4 text-sm text-amber-950"
          >
            Unlocked, but Codex educational content is currently unavailable.
          </div>
        )
      ) : null}
    </section>
  );
}
