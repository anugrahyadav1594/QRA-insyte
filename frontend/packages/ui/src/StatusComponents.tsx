import React from 'react';

export interface RetryControlProps {
  onRetry: () => void;
  disabled?: boolean;
  label?: string;
}

export function RetryControl({
  onRetry,
  disabled = false,
  label = 'Retry',
}: RetryControlProps) {
  return (
    <button
      type="button"
      onClick={onRetry}
      disabled={disabled}
      aria-busy={disabled}
      className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-md border border-slate-800 bg-slate-900 px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-slate-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60 motion-reduce:transition-none"
    >
      <span aria-hidden="true" className="mr-2">
        ↻
      </span>
      {label}
    </button>
  );
}

export interface LoadingStateProps {
  label?: string;
}

export function LoadingState({ label = 'Loading authoritative state…' }: LoadingStateProps) {
  return (
    <div
      role="status"
      aria-live="polite"
      aria-busy="true"
      className="flex min-h-[120px] flex-col items-center justify-center gap-3 rounded-lg border border-slate-300 bg-slate-50 p-6 text-slate-900"
    >
      <span
        aria-hidden="true"
        className="h-6 w-6 animate-spin rounded-full border-2 border-slate-400 border-t-slate-900 motion-reduce:animate-none"
      />
      <p className="text-sm font-medium">{label}</p>
    </div>
  );
}

export interface EmptyStateProps {
  title?: string;
  description?: string;
  action?: React.ReactNode;
}

export function EmptyState({
  title = 'Nothing to display yet',
  description = 'No records were returned by the server.',
  action,
}: EmptyStateProps) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="flex min-h-[120px] flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-slate-400 bg-white p-6 text-center text-slate-900"
    >
      <span
        aria-hidden="true"
        className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-slate-400 text-sm font-bold text-slate-700"
      >
        ∅
      </span>
      <h2 className="text-base font-semibold">{title}</h2>
      <p className="max-w-md text-sm text-slate-700">{description}</p>
      {action ? <div className="mt-2">{action}</div> : null}
    </div>
  );
}

export interface ErrorStateProps {
  title?: string;
  message: string;
  onRetry?: () => void;
  retryDisabled?: boolean;
}

export function ErrorState({
  title = 'Unable to complete request',
  message,
  onRetry,
  retryDisabled = false,
}: ErrorStateProps) {
  return (
    <div
      role="alert"
      className="flex flex-col items-start gap-3 rounded-lg border border-red-400 bg-red-50 p-5 text-red-950"
    >
      <div className="flex items-center gap-2">
        <span
          aria-hidden="true"
          className="inline-flex h-6 w-6 items-center justify-center rounded-full border border-red-700 bg-white text-xs font-bold text-red-900"
        >
          !
        </span>
        <h2 className="text-base font-semibold">{title}</h2>
      </div>
      <p className="text-sm text-red-950">{message}</p>
      {onRetry ? <RetryControl onRetry={onRetry} disabled={retryDisabled} /> : null}
    </div>
  );
}

export interface UnavailableStateProps {
  title?: string;
  message?: string;
  onRetry?: () => void;
  retryDisabled?: boolean;
}

export function UnavailableState({
  title = 'State unavailable',
  message = 'The server returned an unrecognized or unavailable state. Access remains locked until verified.',
  onRetry,
  retryDisabled = false,
}: UnavailableStateProps) {
  return (
    <div
      role="alert"
      className="flex flex-col items-start gap-3 rounded-lg border border-amber-500 bg-amber-50 p-5 text-amber-950"
    >
      <div className="flex items-center gap-2">
        <span
          aria-hidden="true"
          className="inline-flex h-6 w-6 items-center justify-center rounded-full border border-amber-800 bg-white text-xs font-bold text-amber-950"
        >
          ⚠
        </span>
        <h2 className="text-base font-semibold">{title}</h2>
      </div>
      <p className="text-sm text-amber-950">{message}</p>
      {onRetry ? <RetryControl onRetry={onRetry} disabled={retryDisabled} /> : null}
    </div>
  );
}

export interface ReconnectBannerProps {
  visible: boolean;
  refreshedNotice?: boolean;
  message?: string;
  refreshedMessage?: string;
  onReconnect: () => void;
  onDismiss?: () => void;
  reconnecting?: boolean;
}

export function ReconnectBanner({
  visible,
  refreshedNotice = false,
  message = 'Connection interrupted. Syncing authoritative state from server.',
  refreshedMessage = 'Screen was refreshed from the server.',
  onReconnect,
  onDismiss,
  reconnecting = false,
}: ReconnectBannerProps) {
  if (!visible && !refreshedNotice) return null;

  return (
    <div
      role="status"
      aria-live="assertive"
      className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-sky-600 bg-sky-50 px-4 py-3 text-sky-950"
    >
      <div className="flex items-center gap-2 text-sm font-medium">
        <span
          aria-hidden="true"
          className="inline-flex h-6 w-6 items-center justify-center rounded-full border border-sky-800 bg-white text-xs font-bold text-sky-950"
        >
          ⇄
        </span>
        <span>{refreshedNotice && !visible ? refreshedMessage : message}</span>
      </div>
      <div className="flex items-center gap-2">
        {visible ? (
          <RetryControl
            onRetry={onReconnect}
            disabled={reconnecting}
            label={reconnecting ? 'Syncing…' : 'Sync now'}
          />
        ) : null}
        {refreshedNotice && onDismiss ? (
          <button
            type="button"
            onClick={onDismiss}
            aria-label="Dismiss server refresh notice"
            className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-md border border-sky-800 bg-white px-3 py-2 text-sm font-semibold text-sky-950 transition-colors hover:bg-sky-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 focus-visible:ring-offset-2 motion-reduce:transition-none"
          >
            Dismiss
          </button>
        ) : null}
      </div>
    </div>
  );
}
