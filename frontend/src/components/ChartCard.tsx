"use client";

import { useState, type ReactNode } from "react";
import {
  BookOpen,
  Check,
  Copy,
  Download,
  ExternalLink,
  X,
} from "lucide-react";
import { getExportUrl } from "@/lib/api";
import type { Citation } from "@/lib/types";
import { cn } from "@/lib/utils";

interface ChartCardProps {
  title: string;
  subtitle?: string;
  citations?: Citation[];
  citation?: Citation | null;
  exportDataset?: string;
  headerRight?: ReactNode;
  footer?: ReactNode;
  className?: string;
  children: ReactNode;
}

function buildCitationText(c: Citation): string {
  return `${c.source_title} (Published ${c.publication_date ?? "N/A"}). Official source: ${c.source_url}. Methodology: ${c.methodology_note}`;
}

export function ChartCard({
  title,
  subtitle,
  citations,
  citation,
  exportDataset,
  headerRight,
  footer,
  className,
  children,
}: ChartCardProps) {
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [copiedIdx, setCopiedIdx] = useState<number | null>(null);

  const resolvedCitations: Citation[] = [];
  if (citation) {
    resolvedCitations.push(citation);
  }
  if (citations && citations.length > 0) {
    for (const item of citations) {
      if (
        !resolvedCitations.some(
          (existing) =>
            existing.source_url === item.source_url &&
            existing.source_title === item.source_title
        )
      ) {
        resolvedCitations.push(item);
      }
    }
  }

  const handleCopy = async (text: string, idx: number) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedIdx(idx);
      setTimeout(() => setCopiedIdx(null), 2000);
    } catch {
      // Clipboard API unavailable in non-secure context
    }
  };

  return (
    <>
      <section
        className={cn(
          "flex flex-col rounded-xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-[#111827]",
          className
        )}
      >
        <div className="flex flex-col gap-3 border-b border-slate-100 px-5 py-4 dark:border-slate-800 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0">
            <h2 className="text-base font-semibold tracking-tight text-slate-900 dark:text-slate-50">
              {title}
            </h2>
            {subtitle && (
              <p className="mt-0.5 text-xs leading-relaxed text-slate-600 dark:text-slate-400">
                {subtitle}
              </p>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-2 shrink-0">
            {headerRight}
            {resolvedCitations.length > 0 && (
              <button
                type="button"
                onClick={() => setDrawerOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-slate-700 transition hover:border-slate-300 hover:bg-slate-100 hover:text-slate-900 dark:border-slate-700 dark:bg-slate-800/80 dark:text-slate-200 dark:hover:border-slate-600 dark:hover:bg-slate-800"
              >
                <BookOpen
                  className="h-3.5 w-3.5 text-blue-700 dark:text-blue-400"
                  aria-hidden="true"
                />
                <span>View Source &amp; Cite</span>
              </button>
            )}
            {exportDataset && (
              <a
                href={getExportUrl(exportDataset, "csv")}
                download
                className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 transition hover:border-slate-300 hover:bg-slate-50 hover:text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:border-slate-600 dark:hover:bg-slate-800"
              >
                <Download
                  className="h-3.5 w-3.5 text-slate-500 dark:text-slate-400"
                  aria-hidden="true"
                />
                <span>Download CSV</span>
              </a>
            )}
          </div>
        </div>

        <div className="flex-1 p-5">{children}</div>

        {footer && (
          <div className="border-t border-slate-100 bg-slate-50/60 px-5 py-3 text-xs text-slate-600 rounded-b-xl dark:border-slate-800 dark:bg-slate-900/60 dark:text-slate-400">
            {footer}
          </div>
        )}
      </section>

      {drawerOpen && (
        <div
          className="fixed inset-0 z-50 flex justify-end bg-slate-950/60 backdrop-blur-[1px]"
          role="dialog"
          aria-modal="true"
          aria-label={`Sources and citations for ${title}`}
          onClick={() => setDrawerOpen(false)}
        >
          <div
            className="flex h-full w-full max-w-lg flex-col bg-white shadow-2xl dark:bg-[#111827] dark:border-l dark:border-slate-800"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between border-b border-slate-200 px-6 py-4 dark:border-slate-800">
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-wider text-blue-700 dark:text-blue-400">
                  Official Source &amp; Provenance
                </p>
                <h3 className="mt-0.5 text-base font-semibold text-slate-900 dark:text-slate-50">
                  {title}
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setDrawerOpen(false)}
                className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100"
                aria-label="Close source drawer"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="flex-1 space-y-4 overflow-y-auto px-6 py-5">
              {resolvedCitations.map((item, idx) => {
                const formatted = buildCitationText(item);
                const isCopied = copiedIdx === idx;
                return (
                  <div
                    key={`${item.source_title}-${idx}`}
                    className="rounded-lg border border-slate-200 bg-slate-50/70 p-4 space-y-3 dark:border-slate-700 dark:bg-slate-900/70"
                  >
                    <div>
                      <h4 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                        {item.source_title}
                      </h4>
                      <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                        Publication date:{" "}
                        <span className="font-medium text-slate-900 dark:text-slate-100 tabular-nums">
                          {item.publication_date || "—"}
                        </span>
                        {item.update_frequency && (
                          <>
                            {" "}
                            · Cadence:{" "}
                            <span className="font-medium text-slate-900 dark:text-slate-100">
                              {item.update_frequency}
                            </span>
                          </>
                        )}
                      </p>
                    </div>

                    <div className="text-xs leading-relaxed text-slate-700 dark:text-slate-300">
                      <span className="font-semibold text-slate-900 dark:text-slate-100">
                        Methodology note:{" "}
                      </span>
                      {item.methodology_note}
                    </div>

                    {item.file_sha256 && (
                      <div className="rounded bg-white px-2.5 py-1.5 border border-slate-200 dark:border-slate-700 dark:bg-slate-950">
                        <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                          Ingested SHA-256 Checksum
                        </span>
                        <p className="mt-0.5 break-all font-mono text-[11px] text-slate-700 dark:text-slate-300">
                          {item.file_sha256}
                        </p>
                      </div>
                    )}

                    <div className="flex flex-wrap items-center gap-2 pt-1">
                      <a
                        href={item.source_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1.5 rounded-md bg-blue-700 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-blue-800 dark:bg-blue-600 dark:hover:bg-blue-500"
                      >
                        <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Open Official Source</span>
                      </a>
                      <button
                        type="button"
                        onClick={() => handleCopy(formatted, idx)}
                        className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
                      >
                        {isCopied ? (
                          <>
                            <Check
                              className="h-3.5 w-3.5 text-teal-700 dark:text-teal-400"
                              aria-hidden="true"
                            />
                            <span className="text-teal-700 dark:text-teal-400">
                              Citation Copied
                            </span>
                          </>
                        ) : (
                          <>
                            <Copy
                              className="h-3.5 w-3.5 text-slate-500 dark:text-slate-400"
                              aria-hidden="true"
                            />
                            <span>Copy Citation</span>
                          </>
                        )}
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>

            {exportDataset && (
              <div className="border-t border-slate-200 bg-slate-50 px-6 py-4 flex items-center justify-between dark:border-slate-800 dark:bg-slate-900">
                <span className="text-xs text-slate-600 dark:text-slate-400">
                  CSV exports include embedded source citation headers.
                </span>
                <a
                  href={getExportUrl(exportDataset, "csv")}
                  download
                  className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:hover:bg-slate-700"
                >
                  <Download className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Download CSV</span>
                </a>
              </div>
            )}
          </div>
        </div>
      )}
    </>
  );
}
