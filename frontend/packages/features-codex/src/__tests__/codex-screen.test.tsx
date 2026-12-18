import '@testing-library/jest-dom/vitest';
import React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { CodexScreen } from '../CodexScreen';

describe('CodexScreen', () => {
  it('renders locked and unlocked variants for Market Foundations', () => {
    const baseReqs = {
      minimumScore: '80',
      maximumScore: '100',
      requiredCriticalChecks: [
        'risk_budget_correct',
        'risk_per_unit_correct',
        'max_position_size_correct',
      ],
    };

    const { rerender } = render(
      <CodexScreen
        entry={{
          id: 'market-foundations',
          title: 'Market Foundations',
          unlocked: false,
          unlockedAt: null,
          badgeUnlocked: false,
          badgeName: 'Market Initiate',
          unlockRequirements: baseReqs,
          contentAvailable: true,
          summary: null,
          content: null,
        }}
      />,
    );

    expect(screen.getByRole('heading', { name: 'Market Foundations' })).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent(/Locked/i);

    rerender(
      <CodexScreen
        entry={{
          id: 'market-foundations',
          title: 'Market Foundations',
          unlocked: true,
          unlockedAt: '2024-02-01T10:00:00Z',
          badgeUnlocked: true,
          badgeName: 'Market Initiate',
          unlockRequirements: baseReqs,
          contentAvailable: true,
          summary: '[PLACEHOLDER-COPY: Market Foundations summary]',
          content: '[PLACEHOLDER-COPY: Market Foundations codex entry]',
        }}
      />,
    );

    expect(screen.getByRole('status')).toHaveTextContent(/Unlocked — Market Initiate/i);
    expect(
      screen.getByText('[PLACEHOLDER-COPY: Market Foundations codex entry]'),
    ).toBeInTheDocument();
  });
});
