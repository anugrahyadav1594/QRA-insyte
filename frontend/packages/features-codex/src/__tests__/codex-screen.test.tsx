import '@testing-library/jest-dom/vitest';
import React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { CodexScreen } from '../CodexScreen';

describe('CodexScreen', () => {
  it('renders locked and unlocked variants for Market Foundations', () => {
    const { rerender } = render(
      <CodexScreen
        entry={{
          id: 'market-foundations',
          title: 'Market Foundations',
          unlocked: false,
          badgeName: 'Market Initiate',
          summary: null,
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
          badgeName: 'Market Initiate',
          summary: '[PLACEHOLDER-COPY: Market Foundations codex entry]',
        }}
      />,
    );

    expect(screen.getByRole('status')).toHaveTextContent(/Unlocked — Market Initiate/i);
    expect(
      screen.getByText('[PLACEHOLDER-COPY: Market Foundations codex entry]'),
    ).toBeInTheDocument();
  });
});
