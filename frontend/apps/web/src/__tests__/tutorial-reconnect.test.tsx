import '@testing-library/jest-dom/vitest';
import React from 'react';
import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { TutorialShell } from '@insyte/features-tutorial';
import { createProvisionalMockAdapter } from '@insyte/mocks';
import { Providers, useReconnectRevision } from '../components/Providers';

describe('Providers reconnect UX with TutorialShell', () => {
  it('refreshes from server on reconnect, clears conflicting draft, and shows dismissible notice', async () => {
    const user = userEvent.setup();
    const adapter = createProvisionalMockAdapter();

    function ShellWithReconnect() {
      const reconnectRevision = useReconnectRevision();
      return (
        <TutorialShell
          adapter={adapter}
          reconnectRevision={reconnectRevision}
          onBackToEntry={vi.fn()}
          onOpenComplete={vi.fn()}
        />
      );
    }

    render(
      <Providers>
        <ShellWithReconnect />
      </Providers>,
    );

    const draftInput = await screen.findByLabelText(/Unsubmitted Draft Scratchpad/i);
    await user.type(draftInput, 'stale local draft');
    expect(draftInput).toHaveValue('stale local draft');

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
});
