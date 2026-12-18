import React from 'react';
import type { CodexEntry } from '@insyte/api-client';

export interface CodexScreenProps {
  readonly entry: CodexEntry;
}

export function CodexScreen({ entry }: CodexScreenProps) {
  return (
    <section
      aria-label="Codex"
      className="space-y-5 rounded-xl border border-slate-300 bg-white p-5 text-slate-900 shadow-sm sm:p-6"
    >
      <header className="space-y-1 border-b border-slate-200 pb-4">
        <p className="text-xs font-semibold uppercase tracking-wide text-slate-700">
          Level 1 Codex
        </p>
        <h1 className="text-2xl font-bold">{entry.title}</h1>
      </header>

      <div
        role="status"
        aria-live="polite"
        className="flex items-center gap-2 rounded-lg border border-slate-300 bg-slate-50 p-4 text-sm font-semibold"
      >
        <span aria-hidden="true">{entry.unlocked ? '★' : '🔒'}</span>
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
