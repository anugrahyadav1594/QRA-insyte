'use client';

import React, { useState } from 'react';
import {
  AssessmentCaseScreen,
  AssessmentEntryScreen,
  AssessmentResultScreen,
  adaptEvaluatorResult,
} from '@insyte/features-assessment';
import { CodexScreen } from '@insyte/features-codex';
import { ProfileScreen } from '@insyte/features-profile';
import { Stage5RiskForm } from '@insyte/features-tutorial';

export default function DevScreensClient() {
  const [activeTab, setActiveTab] = useState<
    'stage5' | 'assessment-entry' | 'assessment-case' | 'assessment-result' | 'profile' | 'codex'
  >('stage5');

  const sampleResult = adaptEvaluatorResult({
    attempt_id: 'dev-fixture-attempt-1',
    attempt_complete: true,
    score: 84,
    graduated: true,
    rubric_version: '1.0.0',
    skill_scores: [
      { skill: 'Structure', score: 28, max_score: 33 },
      { skill: 'Levels', score: 28, max_score: 33 },
      { skill: 'Risk', score: 28, max_score: 34 },
    ],
    question_results: [
      { id: 'case-1', awarded: 28, max: 33, correctness: 'correct', reason_code: 'OK' },
      { id: 'case-2', awarded: 28, max: 33, correctness: 'correct', reason_code: 'OK' },
      { id: 'case-3', awarded: 28, max: 34, correctness: 'partial', reason_code: 'ZONE_WIDTH' },
    ],
    critical_flags: {
      risk_budget_correct: true,
      risk_per_unit_correct: true,
      max_position_size_correct: true,
    },
    feedback: ['[PLACEHOLDER-COPY: dev fixture feedback]'],
    xp_delta: 100,
    xp_balance: 100,
    best_score: 84,
  });

  return (
    <main className="mx-auto max-w-6xl space-y-6 p-4">
      <div
        role="status"
        className="rounded border border-amber-400 bg-amber-50 px-3 py-2 text-xs font-bold text-amber-950"
      >
        DEV-FIXTURE-ONLY — Prop-driven screen preview (excluded from production).
      </div>

      <nav aria-label="Dev screen selector" className="flex flex-wrap gap-2">
        {(
          [
            ['stage5', 'Stage 5 Form'],
            ['assessment-entry', 'Assessment Entry'],
            ['assessment-case', 'Assessment Case'],
            ['assessment-result', 'Assessment Result'],
            ['profile', 'Profile'],
            ['codex', 'Codex'],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            aria-pressed={activeTab === id}
            onClick={() => setActiveTab(id)}
            className={`inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-md border px-3 py-2 text-xs font-semibold focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 ${
              activeTab === id
                ? 'border-slate-900 bg-slate-900 text-white'
                : 'border-slate-400 bg-white text-slate-900'
            }`}
          >
            {label}
          </button>
        ))}
      </nav>

      {activeTab === 'stage5' ? <Stage5RiskForm onSubmit={() => {}} /> : null}
      {activeTab === 'assessment-entry' ? (
        <AssessmentEntryScreen
          model={{ unlocked: true }}
          onStartAssessment={() => {}}
          onBackToTutorial={() => {}}
        />
      ) : null}
      {activeTab === 'assessment-case' ? (
        <AssessmentCaseScreen
          model={{
            attemptId: 'dev-fixture-attempt-1',
            caseNumber: 1,
            totalCases: 3,
            questionPrompt: '[PLACEHOLDER-COPY: dev fixture case prompt]',
            hintsRemaining: 3,
            activeHintText: null,
            pending: false,
          }}
          chartSlot={<p className="text-sm text-slate-700">Permitted-candle chart slot</p>}
          onRequestHint={() => {}}
          onSubmitCase={() => {}}
        />
      ) : null}
      {activeTab === 'assessment-result' ? (
        <AssessmentResultScreen result={sampleResult} onRetryAssessment={() => {}} />
      ) : null}
      {activeTab === 'profile' ? (
        <ProfileScreen
          progressionState="graduated"
          profile={{
            id: '00000000-0000-4000-8000-000000000001',
            name: 'Learner (Dev Fixture)',
            photoUrl: null,
            email: 'learner@example.com',
            xpBalance: '100',
            state: 'graduated',
            completedStages: [1, 2, 3, 4, 5, 6],
            completedStagesCount: 6,
            totalStages: 6,
            tutorialCompleted: true,
            bestAssessmentScore: '84',
            graduated: true,
            badgeUnlocked: true,
            badgeName: 'Market Initiate',
          }}
        />
      ) : null}
      {activeTab === 'codex' ? (
        <CodexScreen
          entry={{
            id: 'market-foundations',
            title: 'Market Foundations',
            unlocked: true,
            unlockedAt: '2024-02-01T10:00:00Z',
            badgeUnlocked: true,
            badgeName: 'Market Initiate',
            unlockRequirements: {
              minimumScore: '80',
              maximumScore: '100',
              requiredCriticalChecks: [
                'risk_budget_correct',
                'risk_per_unit_correct',
                'max_position_size_correct',
              ],
            },
            contentAvailable: true,
            summary: '[PLACEHOLDER-COPY: Market Foundations summary]',
            content: '[PLACEHOLDER-COPY: Market Foundations codex entry]',
          }}
        />
      ) : null}
    </main>
  );
}
