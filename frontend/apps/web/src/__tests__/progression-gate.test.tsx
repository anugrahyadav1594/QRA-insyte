import '@testing-library/jest-dom/vitest';
import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { PROGRESSION_STATES, type ProgressionSnapshot } from '@insyte/api-client';
import { createProvisionalMockAdapter } from '@insyte/mocks';
import { EmptyState, ReconnectBanner } from '@insyte/ui';
import { Providers } from '../components/Providers';
import { ProgressionGate } from '../components/ProgressionGate';

describe('ProgressionGate & shared UI states', () => {
  it.each(PROGRESSION_STATES)('renders progression state "%s"', async (state) => {
    const snapshot: ProgressionSnapshot = {
      state,
      assessmentEligible: state === 'assessment_available' || state === 'graduated',
      currentStage: 1,
      completedStagesCount: state === 'not_started' ? 0 : 6,
      totalStages: 6,
      xpBalance: state === 'graduated' ? '100' : '0',
      bestScore: state === 'graduated' ? '84' : null,
      graduated: state === 'graduated',
    };
    const adapter = createProvisionalMockAdapter({
      getProgression: async () => snapshot,
    });

    render(
      <Providers isProvisionalMock>
        <ProgressionGate adapter={adapter} />
      </Providers>,
    );

    expect(screen.getByText(/Loading progression state/i)).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByLabelText('Level 1 Progression Foundation')).toBeInTheDocument();
    });
  });

  it('renders UnavailableState when backend returns an unknown progression state', async () => {
    const adapter = createProvisionalMockAdapter({
      getProgression: async () => ({
        state: 'bogus_state',
        assessmentEligible: true,
        currentStage: null,
        completedStagesCount: 0,
        totalStages: 6,
        xpBalance: '0',
        bestScore: null,
        graduated: false,
      }),
    });

    render(
      <Providers>
        <ProgressionGate adapter={adapter} />
      </Providers>,
    );

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/State unavailable/i);
    });
    expect(screen.queryByText(/Unlocked/i)).not.toBeInTheDocument();
  });

  it('renders ErrorState and retries when RetryControl is clicked', async () => {
    const user = userEvent.setup();
    const getProgression = vi
      .fn()
      .mockRejectedValueOnce(new Error('Backend down'))
      .mockRejectedValueOnce(new Error('Backend down'))
      .mockResolvedValueOnce({
        state: 'not_started',
        assessmentEligible: false,
        currentStage: 1,
        completedStagesCount: 0,
        totalStages: 6,
        xpBalance: '0',
        bestScore: null,
        graduated: false,
      });

    const adapter = createProvisionalMockAdapter({ getProgression });

    render(
      <Providers>
        <ProgressionGate adapter={adapter} />
      </Providers>,
    );

    await waitFor(
      () => {
        expect(screen.getByRole('alert')).toHaveTextContent('Backend down');
      },
      { timeout: 3500 },
    );

    await user.click(screen.getByRole('button', { name: /retry/i }));

    await waitFor(() => {
      expect(screen.getByLabelText('Level 1 Progression Foundation')).toBeInTheDocument();
    });
    expect(getProgression).toHaveBeenCalledTimes(3);
  });

  it('renders EmptyState and ReconnectBanner', async () => {
    const user = userEvent.setup();
    const onReconnect = vi.fn();

    render(
      <>
        <ReconnectBanner visible onReconnect={onReconnect} />
        <EmptyState />
      </>,
    );

    expect(screen.getByText(/Nothing to display yet/i)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /sync now/i }));
    expect(onReconnect).toHaveBeenCalledTimes(1);
  });
});
