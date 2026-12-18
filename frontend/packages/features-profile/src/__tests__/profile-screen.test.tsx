import '@testing-library/jest-dom/vitest';
import React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { PROGRESSION_STATES } from '@insyte/api-client';
import { ProfileScreen } from '../ProfileScreen';

describe('ProfileScreen', () => {
  it.each(PROGRESSION_STATES)('renders profile for progression state "%s"', (state) => {
    render(
      <ProfileScreen
        progressionState={state}
        profile={{
          id: '00000000-0000-4000-8000-000000000001',
          name: 'Asha',
          photoUrl: null,
          email: 'asha@example.com',
          xpBalance: '120',
          state,
          completedStages: [1, 2, 3, 4, 5, 6],
          completedStagesCount: 6,
          totalStages: 6,
          tutorialCompleted: true,
          bestAssessmentScore: state === 'graduated' ? '88' : null,
          graduated: state === 'graduated',
          badgeUnlocked: state === 'graduated',
          badgeName: 'Market Initiate',
        }}
      />,
    );

    expect(screen.getByText('Asha')).toBeInTheDocument();
    expect(screen.getByText('asha@example.com')).toBeInTheDocument();
    expect(screen.getByTestId('profile-xp-balance')).toHaveTextContent('120');
    expect(screen.getByTestId('profile-tutorial-progress')).toHaveTextContent('6 / 6 stages');
    expect(screen.getByTestId('profile-badge')).toHaveTextContent(
      state === 'graduated' ? 'Market Initiate — Unlocked' : 'Market Initiate — Locked',
    );
  });

  it('renders UnavailableState for unknown progression state', () => {
    render(
      <ProfileScreen
        progressionState="unknown_state"
        profile={{
          id: '00000000-0000-4000-8000-000000000001',
          name: 'Asha',
          photoUrl: null,
          email: 'asha@example.com',
          xpBalance: '0',
          state: 'unknown_state',
          completedStages: [],
          completedStagesCount: 0,
          totalStages: 6,
          tutorialCompleted: false,
          bestAssessmentScore: null,
          graduated: false,
          badgeUnlocked: false,
          badgeName: 'Market Initiate',
        }}
      />,
    );

    expect(screen.getByRole('alert')).toHaveTextContent(/State unavailable/i);
  });
});
