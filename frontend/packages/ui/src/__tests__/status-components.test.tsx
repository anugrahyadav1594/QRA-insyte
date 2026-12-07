import '@testing-library/jest-dom/vitest';
import React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import {
  EmptyState,
  ErrorState,
  LoadingState,
  ReconnectBanner,
  RetryControl,
  UnavailableState,
} from '../StatusComponents';

describe('Accessible shared status components', () => {
  it('exposes proper roles, live regions, and accessible names without bracket tags', () => {
    render(
      <>
        <LoadingState />
        <EmptyState />
        <ErrorState message="Network timeout" onRetry={vi.fn()} />
        <UnavailableState />
        <ReconnectBanner visible refreshedNotice onReconnect={vi.fn()} onDismiss={vi.fn()} />
        <RetryControl onRetry={vi.fn()} disabled />
      </>,
    );

    const statuses = screen.getAllByRole('status');
    expect(statuses.length).toBeGreaterThanOrEqual(3);
    expect(screen.getAllByRole('alert')).toHaveLength(2);
    expect(screen.getByRole('button', { name: /Dismiss server refresh notice/i })).toBeInTheDocument();
  });
});
