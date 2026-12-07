import '@testing-library/jest-dom/vitest';
import React from 'react';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { Stage5RiskForm } from '../Stage5RiskForm';

describe('Stage5RiskForm', () => {
  it('validates shape/bounds (integer quantity, non-negative) and associates errors via aria-describedby', async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();

    render(<Stage5RiskForm onSubmit={onSubmit} />);

    const qtyInput = screen.getByLabelText(/Max Position Quantity \(units\)/i);
    await user.type(qtyInput, '12.5');
    await user.click(screen.getByRole('button', { name: /Submit Risk Plan/i }));

    expect(onSubmit).not.toHaveBeenCalled();
    const errorEl = screen.getByText(/Max Position Quantity must be a whole integer\./i);
    expect(errorEl).toHaveAttribute('role', 'alert');
    expect(qtyInput).toHaveAttribute('aria-describedby', errorEl.id);
  });

  it('submits no-trade option without requiring numeric fields and disables while pending', async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();

    const { rerender } = render(<Stage5RiskForm onSubmit={onSubmit} />);

    await user.click(screen.getByLabelText(/No-Trade Option/i));
    await user.click(screen.getByRole('button', { name: /Submit Risk Plan/i }));

    expect(onSubmit).toHaveBeenCalledWith({
      noTrade: true,
      riskBudget: null,
      riskPerUnit: null,
      maxPositionQuantity: null,
      equity: null,
      riskPercent: null,
      entryPrice: null,
      stopPrice: null,
      quantity: null,
    });

    rerender(<Stage5RiskForm pending onSubmit={onSubmit} />);
    expect(screen.getByRole('button', { name: /Submitting/i })).toBeDisabled();
  });
});
