import { Info } from "lucide-react";
import { cn } from "@/lib/utils";
import type { UnpublishedMetric } from "@/lib/types";

interface UnpublishedBadgeProps {
  metric?: UnpublishedMetric;
  label?: string;
  reason?: string;
  compact?: boolean;
  className?: string;
}

export function UnpublishedBadge({
  metric,
  label,
  reason,
  compact = false,
  className,
}: UnpublishedBadgeProps) {
  const badgeText = metric?.badge || "Not Published in Official Records";
  const heading = label || metric?.metric_label;
  const explanation =
    reason ||
    metric?.reason ||
    "This metric is not published in official UK government statistical releases and is never estimated or fabricated.";

  if (compact) {
    return (
      <span
        className={cn(
          "inline-flex items-center gap-1.5 rounded-md border border-amber-300/80 bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-900 dark:border-amber-500/30 dark:bg-amber-950/50 dark:text-amber-200",
          className
        )}
        title={explanation}
      >
        <Info
          className="h-3.5 w-3.5 shrink-0 text-amber-700 dark:text-amber-400"
          aria-hidden="true"
        />
        <span>{badgeText}</span>
      </span>
    );
  }

  return (
    <div
      className={cn(
        "rounded-lg border border-amber-200 bg-amber-50/70 p-3.5 text-sm text-slate-800 dark:border-amber-500/30 dark:bg-amber-950/35 dark:text-slate-200",
        className
      )}
      role="note"
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className="inline-flex items-center gap-1.5 rounded-md border border-amber-300 bg-amber-100/80 px-2 py-0.5 text-xs font-semibold uppercase tracking-wide text-amber-900 dark:border-amber-500/40 dark:bg-amber-900/60 dark:text-amber-200">
          <Info className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          {badgeText}
        </span>
        {heading && (
          <span className="font-semibold text-slate-900 dark:text-slate-100">
            {heading}
          </span>
        )}
      </div>
      <p className="mt-1.5 text-xs leading-relaxed text-slate-700 dark:text-slate-300">
        {explanation}
      </p>
    </div>
  );
}
