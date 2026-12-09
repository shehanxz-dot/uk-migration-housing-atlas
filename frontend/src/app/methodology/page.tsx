"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  ExternalLink,
  ShieldCheck,
} from "lucide-react";
import { getSources } from "@/lib/api";
import type { SourcesResponse } from "@/lib/types";
import { formatNumber } from "@/lib/utils";
import { ErrorBanner, PageLoadingSkeleton } from "@/components/StatusStates";
import { UnpublishedBadge } from "@/components/UnpublishedBadge";

export default function MethodologyPage() {
  const [data, setData] = useState<SourcesResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await getSources();
      setData(res);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to load official sources catalogue."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  if (loading) {
    return (
      <PageLoadingSkeleton title="Loading official data provenance & methodology..." />
    );
  }

  if (error || !data) {
    return (
      <ErrorBanner
        message={error || "No sources metadata returned from API."}
        onRetry={loadData}
      />
    );
  }

  return (
    <div className="space-y-8">
      <div className="border-b border-slate-200 pb-6 dark:border-slate-800">
        <p className="text-xs font-semibold uppercase tracking-wider text-blue-700 dark:text-blue-400">
          Provenance, Transparency &amp; Statistical Governance
        </p>
        <h1 className="mt-1 text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-50 sm:text-3xl">
          Methodology, Official Sources &amp; Data Gaps
        </h1>
        <p className="mt-2 max-w-3xl text-sm leading-relaxed text-slate-600 dark:text-slate-400">
          Every dataset in the UK Migration &amp; Housing Atlas is ingested
          directly from official UK government statistical portals, reconciled
          to 0% tolerance against published totals, and tracked with SHA-256
          file hashes.
        </p>
      </div>

      {/* GDPR & Integrity Pillars */}
      <div className="grid gap-4 md:grid-cols-2">
        <div className="rounded-xl border border-teal-200 bg-teal-50/60 p-5 dark:border-teal-500/30 dark:bg-teal-950/35">
          <div className="flex items-center gap-2 text-sm font-semibold text-teal-950 dark:text-teal-200">
            <ShieldCheck
              className="h-5 w-5 text-teal-700 dark:text-teal-400"
              aria-hidden="true"
            />
            <span>Strict UK GDPR Redaction Policy</span>
          </div>
          <p className="mt-2 text-xs leading-relaxed text-teal-900 dark:text-teal-200/85">
            Public local authority HMO registers frequently contain private
            landlord names, residential addresses, personal emails, and
            telephone numbers. Our ingestion pipeline strips all personal
            identifiers prior to database storage, retaining only non-personal
            property postcodes, licence references, occupancy limits, and
            validity dates.
          </p>
        </div>

        <div className="rounded-xl border border-blue-200 bg-blue-50/60 p-5 dark:border-blue-500/30 dark:bg-blue-950/35">
          <div className="flex items-center gap-2 text-sm font-semibold text-blue-950 dark:text-blue-200">
            <CheckCircle2
              className="h-5 w-5 text-blue-700 dark:text-blue-400"
              aria-hidden="true"
            />
            <span>Zero-Fabrication &amp; Per-Capita Normalization</span>
          </div>
          <p className="mt-2 text-xs leading-relaxed text-blue-900 dark:text-blue-200/85">
            All local authority metrics are normalized per 1,000 residents using
            ONS mid-year population estimates. Metrics that are not published in
            official UK records — including devolved-nation equivalents where
            English IMD does not apply — are explicitly labelled as unpublished
            rather than imputed.
          </p>
        </div>
      </div>

      {/* All 11 Official Sources Table */}
      <section className="rounded-xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-[#111827]">
        <div className="border-b border-slate-200 px-6 py-4 dark:border-slate-800">
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            Registered Official UK Government Sources ({data.sources.length})
          </h2>
          <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400">
            Live provenance registry loaded from{" "}
            <code className="rounded bg-slate-100 px-1 py-0.5 font-mono text-[11px] dark:bg-slate-800 dark:text-slate-200">
              GET /api/v1/sources
            </code>
            .
          </p>
        </div>

        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-xs dark:divide-slate-800">
            <thead className="bg-slate-50 font-semibold uppercase tracking-wider text-slate-600 dark:bg-slate-900/80 dark:text-slate-400">
              <tr>
                <th className="px-4 py-3 text-left">Official Publication</th>
                <th className="px-4 py-3 text-left">Publication Date</th>
                <th className="px-4 py-3 text-left">Update Cadence</th>
                <th className="px-4 py-3 text-right">Rows</th>
                <th className="px-4 py-3 text-left">Methodology Note</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 bg-white dark:divide-slate-800/80 dark:bg-[#111827]">
              {data.sources.map((src, idx) => (
                <tr
                  key={src.source_key || `${src.source_title}-${idx}`}
                  className="hover:bg-slate-50/70 dark:hover:bg-slate-800/50"
                >
                  <td className="px-4 py-3 align-top">
                    <a
                      href={src.source_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-start gap-1.5 font-semibold text-blue-700 hover:underline dark:text-blue-400"
                    >
                      <span>{src.source_title}</span>
                      <ExternalLink
                        className="mt-0.5 h-3 w-3 shrink-0"
                        aria-hidden="true"
                      />
                    </a>
                    {src.file_sha256 && (
                      <div className="mt-1 font-mono text-[10px] text-slate-400 dark:text-slate-500">
                        SHA-256: {src.file_sha256.slice(0, 16)}&hellip;
                      </div>
                    )}
                  </td>
                  <td className="px-4 py-3 align-top tabular-nums text-slate-700 dark:text-slate-300 whitespace-nowrap">
                    {src.publication_date || "—"}
                  </td>
                  <td className="px-4 py-3 align-top text-slate-700 dark:text-slate-300 whitespace-nowrap">
                    {src.update_frequency || "Periodic"}
                  </td>
                  <td className="px-4 py-3 align-top text-right tabular-nums text-slate-700 dark:text-slate-300">
                    {formatNumber(src.row_count)}
                  </td>
                  <td className="px-4 py-3 align-top max-w-md leading-relaxed text-slate-600 dark:text-slate-400">
                    {src.methodology_note}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Unpublished Metrics Table */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm space-y-4 dark:border-slate-800 dark:bg-[#111827]">
        <div>
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            Explicitly Unpublished Metrics Catalogue
          </h2>
          <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400">
            Metrics commonly requested in public debate that are absent from
            official UK government statistical publications.
          </p>
        </div>
        <div className="grid gap-3 md:grid-cols-2">
          {data.unpublished_metrics.map((metric, idx) => (
            <UnpublishedBadge key={idx} metric={metric} />
          ))}
        </div>
      </section>

      {/* Statistical Caveats */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm space-y-3 dark:border-slate-800 dark:bg-[#111827]">
        <div className="flex items-center gap-2">
          <AlertCircle
            className="h-5 w-5 text-amber-700 dark:text-amber-400"
            aria-hidden="true"
          />
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            Key Statistical Caveats
          </h2>
        </div>
        <ul className="list-disc space-y-2 pl-5 text-xs leading-relaxed text-slate-700 dark:text-slate-300">
          {data.statistical_caveats.map((caveat, idx) => (
            <li key={idx}>{caveat}</li>
          ))}
        </ul>
      </section>
    </div>
  );
}
