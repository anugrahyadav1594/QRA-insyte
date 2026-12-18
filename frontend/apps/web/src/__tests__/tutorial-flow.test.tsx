import '@testing-library/jest-dom/vitest';
import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { TutorialShell } from '@insyte/features-tutorial';
import { createProvisionalMockAdapter } from '@insyte/mocks';
import { Providers } from '../components/Providers';

describe('TutorialShell end-to-end stage progression', () => {
  it('submits Stage 1, advances to Stage 2, and updates stage heading', async () => {
    const user = userEvent.setup();
    const adapter = createProvisionalMockAdapter();

    render(
      <Providers>
        <TutorialShell
          adapter={adapter}
          onBackToEntry={vi.fn()}
          onOpenComplete={vi.fn()}
        />
      </Providers>,
    );

    expect(await screen.findByRole('heading', { name: 'Understand a Candle' })).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText('candle_direction'), 'Bullish');
    await user.click(screen.getByRole('button', { name: /Submit Checkpoint/i }));

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Continue Replay/i })).toBeEnabled();
    });

    await user.click(screen.getByRole('button', { name: /Continue Replay/i }));

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Read Market Structure' })).toBeInTheDocument();
    });
  });
});
