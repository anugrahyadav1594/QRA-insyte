import React, { useState } from 'react';

export interface Stage5RiskFormSubmission {
  readonly noTrade: boolean;
  readonly riskBudget: number | null;
  readonly riskPerUnit: number | null;
  readonly maxPositionQuantity: number | null;
  readonly equity: number | null;
  readonly riskPercent: number | null;
  readonly entryPrice: number | null;
  readonly stopPrice: number | null;
  readonly quantity: number | null;
}

export interface Stage5RiskFormProps {
  readonly pending?: boolean;
  readonly serverFeedback?: string | null;
  readonly onSubmit: (payload: Stage5RiskFormSubmission) => void;
}

interface FieldConfig {
  readonly key: keyof Omit<Stage5RiskFormSubmission, 'noTrade'>;
  readonly label: string;
  readonly unit: string;
  readonly integerOnly?: boolean;
  readonly positiveOnly?: boolean;
}

const SEPARATE_SUBMISSION_FIELDS: readonly FieldConfig[] = [
  { key: 'riskBudget', label: 'Risk Budget', unit: '$', positiveOnly: false },
  { key: 'riskPerUnit', label: 'Risk Per Unit', unit: '$/unit', positiveOnly: true },
  {
    key: 'maxPositionQuantity',
    label: 'Max Position Quantity',
    unit: 'units',
    integerOnly: true,
    positiveOnly: false,
  },
];

const PLAN_CONTEXT_FIELDS: readonly FieldConfig[] = [
  { key: 'equity', label: 'Account Equity', unit: '$', positiveOnly: true },
  { key: 'riskPercent', label: 'Risk Percentage', unit: '%', positiveOnly: false },
  { key: 'entryPrice', label: 'Entry Price', unit: '$', positiveOnly: true },
  { key: 'stopPrice', label: 'Stop Price', unit: '$', positiveOnly: true },
  { key: 'quantity', label: 'Planned Quantity', unit: 'units', integerOnly: true, positiveOnly: false },
];

type RawValues = Record<keyof Omit<Stage5RiskFormSubmission, 'noTrade'>, string>;
type FieldErrors = Partial<Record<keyof Omit<Stage5RiskFormSubmission, 'noTrade'>, string>>;

function validateNumericField(raw: string, cfg: FieldConfig): { value: number | null; error?: string } {
  const trimmed = raw.trim();
  if (trimmed === '') {
    return { value: null, error: `${cfg.label} is required.` };
  }
  const num = Number(trimmed);
  if (!Number.isFinite(num)) {
    return { value: null, error: `${cfg.label} must be a finite number.` };
  }
  if (cfg.positiveOnly ? num <= 0 : num < 0) {
    return {
      value: null,
      error: cfg.positiveOnly
        ? `${cfg.label} must be greater than 0.`
        : `${cfg.label} must be 0 or greater.`,
    };
  }
  if (cfg.integerOnly && !Number.isInteger(num)) {
    return { value: null, error: `${cfg.label} must be a whole integer.` };
  }
  return { value: num };
}

export function Stage5RiskForm({
  pending = false,
  serverFeedback = null,
  onSubmit,
}: Stage5RiskFormProps) {
  const [noTrade, setNoTrade] = useState(false);
  const [values, setValues] = useState<RawValues>({
    riskBudget: '',
    riskPerUnit: '',
    maxPositionQuantity: '',
    equity: '',
    riskPercent: '',
    entryPrice: '',
    stopPrice: '',
    quantity: '',
  });
  const [errors, setErrors] = useState<FieldErrors>({});

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (pending) return;

    if (noTrade) {
      setErrors({});
      onSubmit({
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
      return;
    }

    const nextErrors: FieldErrors = {};
    const parsed: Partial<Record<keyof RawValues, number | null>> = {};

    for (const cfg of [...SEPARATE_SUBMISSION_FIELDS, ...PLAN_CONTEXT_FIELDS]) {
      const res = validateNumericField(values[cfg.key], cfg);
      if (res.error) {
        nextErrors[cfg.key] = res.error;
      } else {
        parsed[cfg.key] = res.value;
      }
    }

    setErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0) return;

    onSubmit({
      noTrade: false,
      riskBudget: parsed.riskBudget ?? null,
      riskPerUnit: parsed.riskPerUnit ?? null,
      maxPositionQuantity: parsed.maxPositionQuantity ?? null,
      equity: parsed.equity ?? null,
      riskPercent: parsed.riskPercent ?? null,
      entryPrice: parsed.entryPrice ?? null,
      stopPrice: parsed.stopPrice ?? null,
      quantity: parsed.quantity ?? null,
    });
  };

  const renderField = (cfg: FieldConfig) => {
    const inputId = `stage5-${cfg.key}`;
    const errorId = `${inputId}-error`;
    const err = errors[cfg.key];
    return (
      <div key={cfg.key} className="space-y-1">
        <label htmlFor={inputId} className="block text-xs font-semibold text-slate-900">
          {cfg.label} ({cfg.unit})
        </label>
        <input
          id={inputId}
          type="number"
          step={cfg.integerOnly ? '1' : 'any'}
          inputMode={cfg.integerOnly ? 'numeric' : 'decimal'}
          disabled={noTrade || pending}
          aria-invalid={err ? true : undefined}
          aria-describedby={err ? errorId : undefined}
          value={values[cfg.key]}
          onChange={(e) => setValues((prev) => ({ ...prev, [cfg.key]: e.target.value }))}
          className="min-h-[44px] w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 disabled:bg-slate-100 disabled:text-slate-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600"
        />
        {err ? (
          <p id={errorId} role="alert" className="text-xs font-medium text-red-900">
            {err}
          </p>
        ) : null}
      </div>
    );
  };

  return (
    <form
      onSubmit={handleSubmit}
      noValidate
      aria-label="Stage 5 Risk Planning Form"
      className="space-y-5 rounded-2xl border-2 border-b-4 border-slate-200 bg-white p-5 text-slate-900"
    >
      <header className="space-y-1">
        <h2 className="text-lg font-bold">Stage 5 — Plan Risk Before a Trade</h2>
        <p className="text-xs text-slate-700">
          [PLACEHOLDER-COPY: stage 5 risk planning instructions]
        </p>
      </header>

      <div className="flex items-center gap-3">
        <input
          id="stage5-no-trade"
          type="checkbox"
          checked={noTrade}
          disabled={pending}
          onChange={(e) => {
            setNoTrade(e.target.checked);
            setErrors({});
          }}
          className="h-6 w-6 min-h-[44px] min-w-[44px] rounded border-slate-400 accent-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600"
        />
        <label htmlFor="stage5-no-trade" className="text-sm font-semibold text-slate-900">
          No-Trade Option (Skip trade setup)
        </label>
      </div>

      <fieldset className="space-y-3 rounded-lg border border-slate-200 bg-slate-50 p-4">
        <legend className="px-1 text-xs font-bold uppercase text-slate-800">
          Submitted Risk Outputs (3 separate fields)
        </legend>
        <div className="grid gap-3 sm:grid-cols-3">
          {SEPARATE_SUBMISSION_FIELDS.map(renderField)}
        </div>
      </fieldset>

      <fieldset className="space-y-3 rounded-lg border border-slate-200 bg-slate-50 p-4">
        <legend className="px-1 text-xs font-bold uppercase text-slate-800">
          Trade Plan Inputs
        </legend>
        <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-5">
          {PLAN_CONTEXT_FIELDS.map(renderField)}
        </div>
      </fieldset>

      {serverFeedback ? (
        <div
          role="status"
          aria-live="polite"
          className="rounded-md border border-slate-300 bg-slate-50 p-3 text-sm text-slate-900"
        >
          {serverFeedback}
        </div>
      ) : null}

      <button
        type="submit"
        disabled={pending}
        aria-busy={pending}
        className="inline-flex min-h-[48px] min-w-[44px] items-center justify-center rounded-2xl border-2 border-b-4 border-[#14532d] bg-[#15803d] px-6 py-2.5 text-sm font-extrabold uppercase tracking-wide text-white transition-colors hover:bg-[#166534] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60 motion-reduce:transition-none"
      >
        {pending ? 'Submitting…' : 'Submit Risk Plan'}
      </button>
    </form>
  );
}
