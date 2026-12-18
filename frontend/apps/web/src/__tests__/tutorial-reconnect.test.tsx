import '@testing-library/jest-dom/vitest';
import React from 'react';
import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { TutorialShell } from '@insyte/features-tutorial';
import { createProvisionalMockAdapter } from '@insyte/mocks';
import { Providers, useReconnectContext } from '../components/Providers';

function ShellWithReconnect({ adapter }: { adapter: ReturnType<typeof createProvisionalMockAdapter> }) {
  const { reconnectRevision, reportDraftReplaced } = useReconnectContext();
  return (
    <TutorialShell
      adapter={adapter}
      reconnectRevision={reconnectRevision}
      onDraftReplaced={reportDraftReplaced}
      onBackToEntry={vi.fn()}
      onOpenComplete={vi.fn()}
    />
  );
}

describe('Providers reconnect UX with TutorialShell', () => {
  it('discards draft and shows dismissible notice ONLY when refetched server state differs', async () => {
    const user = userEvent.setup();
    let stageNumber = 1;
    const adapter = createProvisionalMockAdapter({
      getTutorialState: async () => ({
        sessionId: '00000000-0000-4000-8000-000000000001',
        status: 'active',
        stageNumber,
        checkpointIndex: 0,
        visibleCandles: [],
        promptId: `stage-${stageNumber}-checkpoint-0`,
        explanation: null,
        prompt: null,
        answerFields: [],
        position: String(stageNumber).repeat(64),
        allowedActions: ['submit'],
        submitted: false,
        feedbackCode: null,
        feedbackMessage: null,
        completed: false,
      }),
    });

    render(
      <Providers>
        <ShellWithReconnect adapter={adapter} />
      </Providers>,
    );

    const draftInput = await screen.findByLabelText(/Unsubmitted Draft Scratchpad/i);
    await user.type(draftInput, 'stale local draft');
    expect(draftInput).toHaveValue('stale local draft');

    // Server advances before reconnect
    stageNumber = 2;

    act(() => {
      window.dispatchEvent(new Event('offline'));
    });
    expect(screen.getByText(/Connection interrupted/i)).toBeInTheDocument();

    act(() => {
      window.dispatchEvent(new Event('online'));
    });

    await waitFor(() => {
      expect(screen.getByText(/Screen was refreshed from the server\./i)).toBeInTheDocument();
      expect(screen.getByLabelText(/Unsubmitted Draft Scratchpad/i)).toHaveValue('');
    });

    await user.click(screen.getByRole('button', { name: /dismiss/i }));
    expect(screen.queryByText(/Screen was refreshed from the server\./i)).not.toBeInTheDocument();
  });

  it('keeps unsubmitted draft and does not show notice when refetched server state is unchanged', async () => {
    const user = userEvent.setup();
    const adapter = createProvisionalMockAdapter();

    render(
      <Providers>
        <ShellWithReconnect adapter={adapter} />
      </Providers>,
    );

    const draftInput = await screen.findByLabelText(/Unsubmitted Draft Scratchpad/i);
    await user.type(draftInput, 'valid local draft');
    expect(draftInput).toHaveValue('valid local draft');

    act(() => {
      window.dispatchEvent(new Event('offline'));
    });
    act(() => {
      window.dispatchEvent(new Event('online'));
    });

    await waitFor(() => {
      expect(screen.queryByText(/Connection interrupted/i)).not.toBeInTheDocument();
    });

    expect(screen.getByLabelText(/Unsubmitted Draft Scratchpad/i)).toHaveValue('valid local draft');
    expect(screen.queryByText(/Screen was refreshed from the server\./i)).not.toBeInTheDocument();
  });
});
