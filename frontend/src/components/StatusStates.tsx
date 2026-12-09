"use client";

import { AlertTriangle, RefreshCw } from "lucide-react";
import { getApiBaseUrl } from "@/lib/api";

export function PageLoadingSkeleton({
  title = "Loading official statistics...",
}: {
  title?: string;
}) {
  return (
    <div className="space-y-6" aria-busy="true" aria-live="polite">
      <div className="space-y-2">
        <div className="h-4 w-48 animate-pulse rounded bg-slate-200 dark:bg-slate-800" />
        <div className="h-8 w-96 max-w-full animate-pulse rounded bg-slate-200 dark:bg-slate-800" />
        <p className="text-xs text-slate-500 dark:text-slate-400">{title}</p>
      </div>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <div
            key={i}
            className="h-28 animate-pulse rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-[#111827]"
          >
            <div className="h-3 w-24 rounded bg-slate-200 dark:bg-slate-800" />
            <div className="mt-4 h-7 w-32 rounded bg-slate-200 dark:bg-slate-800" />
            <div className="mt-3 h-3 w-20 rounded bg-slate-100 dark:bg-slate-800/70" />
          </div>
        ))}
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="h-80 animate-pulse rounded-xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-[#111827]" />
        <div className="h-80 animate-pulse rounded-xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-[#111827]" />
      </div>
    </div>
  );
}

export function ErrorBanner({
  title = "Unable to load data from Atlas API",
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="rounded-xl border border-rose-200 bg-white p-6 shadow-sm dark:border-rose-500/30 dark:bg-[#111827]"
    >
      <div className="flex items-start gap-3">
        <div className="rounded-lg bg-rose-50 p-2 text-rose-700 dark:bg-rose-950/60 dark:text-rose-400">
          <AlertTriangle className="h-5 w-5" aria-hidden="true" />
        </div>
        <div className="flex-1 space-y-2">
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            {title}
          </h2>
          <p className="text-sm text-slate-600 dark:text-slate-300">
            {message}
          </p>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Configured API endpoint:{" "}
            <code className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-slate-800 dark:bg-slate-800 dark:text-slate-200">
              {getApiBaseUrl() || "same-origin (/api/v1)"}
            </code>
          </p>
          {onRetry && (
            <div className="pt-1">
              <button
                type="button"
                onClick={onRetry}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 shadow-sm transition hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:hover:bg-slate-700"
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                Retry request
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
