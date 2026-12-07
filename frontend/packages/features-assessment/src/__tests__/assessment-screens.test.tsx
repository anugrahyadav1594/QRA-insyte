import '@testing-library/jest-dom/vitest';
import React from 'react';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { AssessmentCaseScreen } from '../AssessmentCaseScreen';
import { AssessmentEntryScreen } from '../AssessmentEntryScreen';
import { AssessmentResultScreen } from '../AssessmentResultScreen';
import { adaptEvaluatorResult } from '../types';

describe('AssessmentEntryScreen', () => {
  it('renders locked and unlocked variants with format details', () => {
    const onStart = vi.fn();
    const { rerender } = render(
      <AssessmentEntryScreen
        model={{ unlocked: false }}
        onStartAssessment={onStart}
        onBackToTutorial={vi.fn()}
      />,
    );

    expect(screen.getByText('3 Cases')).toBeInTheDocument();
    expect(screen.getByText('100 marks')).toBeInTheDocument();
    expect(screen.getByText('80 marks')).toBeInTheDocument();
    expect(screen.getByText('3 hints per attempt')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Start Assessment/i })).toBeDisabled();

    rerender(
      <AssessmentEntryScreen
        model={{ unlocked: true }}
        onStartAssessment={onStart}
        onBackToTutorial={vi.fn()}
      />,
    );

    expect(screen.getByRole('button', { name: /Start Assessment/i })).toBeEnabled();
  });
});

describe('AssessmentCaseScreen', () => {
  it('displays exact hintsRemaining prop without local decrement and disables while pending', async () => {
    const user = userEvent.setup();
    const onHint = vi.fn();
    const onSubmit = vi.fn();

    const { rerender } = render(
      <AssessmentCaseScreen
        model={{
          attemptId: 'att-1',
          caseNumber: 2,
          totalCases: 3,
          questionPrompt: '[PLACEHOLDER-COPY: case 2 prompt]',
          hintsRemaining: 2,
          activeHintText: null,
          pending: false,
        }}
        chartSlot={<div>Chart slot</div>}
        onRequestHint={onHint}
        onSubmitCase={onSubmit}
      />,
    );

    expect(screen.getByText('Hints remaining: 2')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /Use Hint \(2 remaining\)/i }));
    expect(onHint).toHaveBeenCalledTimes(1);
    expect(screen.getByText('Hints remaining: 2')).toBeInTheDocument();

    rerender(
      <AssessmentCaseScreen
        model={{
          attemptId: 'att-1',
          caseNumber: 2,
          totalCases: 3,
          questionPrompt: '[PLACEHOLDER-COPY: case 2 prompt]',
          hintsRemaining: 2,
          activeHintText: null,
          pending: true,
        }}
        chartSlot={<div>Chart slot</div>}
        onRequestHint={onHint}
        onSubmitCase={onSubmit}
      />,
    );

    expect(screen.getByRole('button', { name: /Requesting Hint/i })).toBeDisabled();
    expect(screen.getByRole('button', { name: /Submitting/i })).toBeDisabled();
  });
});

describe('AssessmentResultScreen', () => {
  it('displays exact score, XP, and best_score with zero arithmetic and gates critical explanations on attempt_complete', () => {
    const baseOutput = adaptEvaluatorResult({
      attempt_id: 'att-9',
      attempt_complete: false,
      score: 73,
      graduated: false,
      rubric_version: 'v1.2',
      skill_scores: [{ skill: 'Risk', score: 21, max_score: 34 }],
      question_results: [
        { id: 'q-1', awarded: 21, max: 34, correctness: 'incorrect', reason_code: 'RISK_CAP' },
      ],
      critical_flags: {
        risk_budget_correct: false,
        risk_per_unit_correct: true,
        max_position_size_correct: true,
        explanations: {
          risk_budget: 'Risk budget exceeded allowed limit.',
        },
      },
      feedback: ['[PLACEHOLDER-COPY: result feedback]'],
      xp_delta: 0,
      xp_balance: 250,
      best_score: 91,
    });

    const { rerender } = render(
      <AssessmentResultScreen result={baseOutput} onRetryAssessment={vi.fn()} />,
    );

    expect(screen.getByTestId('result-score')).toHaveTextContent('73');
    expect(screen.getByTestId('result-graduated')).toHaveTextContent('Not Graduated');
    expect(screen.getByTestId('result-xp-delta')).toHaveTextContent('0');
    expect(screen.getByTestId('result-xp-balance')).toHaveTextContent('250');
    expect(screen.getByTestId('result-best-score')).toHaveTextContent('91');
    expect(screen.queryByText('Risk budget exceeded allowed limit.')).not.toBeInTheDocument();

    rerender(
      <AssessmentResultScreen
        result={{ ...baseOutput, attempt_complete: true }}
        onRetryAssessment={vi.fn()}
      />,
    );

    expect(screen.getByText('Risk budget exceeded allowed limit.')).toBeInTheDocument();
  });
});
