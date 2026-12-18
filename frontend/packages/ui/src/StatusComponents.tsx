import React from 'react';
import {
  IconAlertCircle,
  IconEmpty,
  IconRefresh,
  IconSync,
  IconWarning,
} from './Icons';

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
      className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-2xl border-2 border-b-4 border-[#075985] bg-[#0369a1] px-4 py-2 text-sm font-bold text-white transition-colors hover:bg-[#075985] active:translate-y-[1px] active:border-b-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60 motion-reduce:transition-none motion-reduce:active:translate-y-0"
    >
      <IconRefresh className="mr-2 h-4 w-4" />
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
      className="flex min-h-[140px] flex-col items-center justify-center gap-3 rounded-2xl border-2 border-b-4 border-slate-200 bg-white p-6 text-slate-900"
    >
      <span
        aria-hidden="true"
        className="h-7 w-7 animate-spin rounded-full border-4 border-slate-200 border-t-[#15803d] motion-reduce:animate-none"
      />
      <p className="text-sm font-bold">{label}</p>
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
      className="flex min-h-[140px] flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed border-slate-300 bg-white p-6 text-center text-slate-900"
    >
      <span
        aria-hidden="true"
        className="inline-flex h-10 w-10 items-center justify-center rounded-2xl border-2 border-slate-300 bg-slate-50 text-slate-700"
      >
        <IconEmpty className="h-5 w-5" />
      </span>
      <h2 className="text-base font-extrabold">{title}</h2>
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
      className="flex flex-col items-start gap-3 rounded-2xl border-2 border-b-4 border-red-300 bg-red-50 p-5 text-red-950"
    >
      <div className="flex items-center gap-2.5">
        <span
          aria-hidden="true"
          className="inline-flex h-7 w-7 items-center justify-center rounded-xl border-2 border-red-700 bg-white text-red-900"
        >
          <IconAlertCircle className="h-4 w-4" />
        </span>
        <h2 className="text-base font-extrabold">{title}</h2>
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
      className="flex flex-col items-start gap-3 rounded-2xl border-2 border-b-4 border-amber-400 bg-amber-50 p-5 text-amber-950"
    >
      <div className="flex items-center gap-2.5">
        <span
          aria-hidden="true"
          className="inline-flex h-7 w-7 items-center justify-center rounded-xl border-2 border-amber-800 bg-white text-amber-950"
        >
          <IconWarning className="h-4 w-4" />
        </span>
        <h2 className="text-base font-extrabold">{title}</h2>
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
      className="mt-2 flex flex-wrap items-center justify-between gap-3 rounded-2xl border-2 border-b-4 border-sky-400 bg-sky-50 px-4 py-3 text-sky-950"
    >
      <div className="flex items-center gap-2 text-sm font-bold">
        <span
          aria-hidden="true"
          className="inline-flex h-7 w-7 items-center justify-center rounded-xl border-2 border-sky-800 bg-white text-sky-950"
        >
          <IconSync className="h-4 w-4" />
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
            className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-2xl border-2 border-b-4 border-sky-700 bg-white px-3.5 py-2 text-sm font-bold text-sky-950 transition-colors hover:bg-sky-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 focus-visible:ring-offset-2 motion-reduce:transition-none"
          >
            Dismiss
          </button>
        ) : null}
      </div>
    </div>
  );
}
