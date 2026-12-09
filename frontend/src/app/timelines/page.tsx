"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertCircle, ExternalLink } from "lucide-react";
import {
  getCouncilBeforeAfter,
  getCouncilDossier,
  getCouncilsPage,
} from "@/lib/api";
import type {
  BeforeAfterResponse,
  CouncilDossierResponse,
  MapSummaryCouncil,
} from "@/lib/types";
import { CHART_PALETTE, formatNumber, formatSignedDelta } from "@/lib/utils";
import { ChartCard } from "@/components/ChartCard";
import { ErrorBanner, PageLoadingSkeleton } from "@/components/StatusStates";
import { useTheme } from "@/components/ThemeProvider";

function quarterToAnchorMonth(quarter: string): string {
  const match = /^(\d{4})-Q([1-4])$/.exec(quarter);
  if (!match) return "";
  const year = match[1];
  const q = Number(match[2]);
  const month = String((q - 1) * 3 + 1).padStart(2, "0");
  return `${year}-${month}`;
}

export default function TimelinesExplorerPage() {
  const { chartTheme } = useTheme();
  const [councils, setCouncils] = useState<MapSummaryCouncil[]>([]);
  const [selectedLad, setSelectedLad] = useState("");
  const [anchorQuarter, setAnchorQuarter] = useState("2023-Q3");
  const [windowMonths, setWindowMonths] = useState(12);

  const [dossier, setDossier] = useState<CouncilDossierResponse | null>(null);
  const [beforeAfter, setBeforeAfter] = useState<BeforeAfterResponse | null>(
    null
  );
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    getCouncilsPage({ limit: 500, sort_by: "lad_name", sort_dir: "asc" })
      .then((res) => {
        if (!active) return;
        setCouncils(res.items);
        if (res.items.length > 0) {
          const preferred =
            res.items.find((c) => c.lad_code === "E08000003") ?? res.items[0];
          setSelectedLad(preferred.lad_code);
        }
      })
      .catch((err) => {
        if (!active) return;
        setError(
          err instanceof Error ? err.message : "Failed to load council list."
        );
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const loadTimelineData = useCallback(async () => {
    if (!selectedLad) return;
    setLoading(true);
    setError(null);
    try {
      const [dos, ba] = await Promise.all([
        getCouncilDossier(selectedLad),
        getCouncilBeforeAfter(selectedLad, anchorQuarter, windowMonths),
      ]);
      setDossier(dos);
      setBeforeAfter(ba);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to load synchronized timeline data."
      );
    } finally {
      setLoading(false);
    }
  }, [selectedLad, anchorQuarter, windowMonths]);

  useEffect(() => {
    if (selectedLad) {
      loadTimelineData();
    }
  }, [selectedLad, loadTimelineData]);

  if (loading && !beforeAfter) {
    return <PageLoadingSkeleton title="Loading crime & housing timelines..." />;
  }

  const tooltipStyle = {
    borderRadius: "8px",
    borderColor: chartTheme.tooltipBorder,
    backgroundColor: chartTheme.tooltipBg,
    color: chartTheme.tooltipText,
    fontSize: "12px",
  };

  const availableQuarters =
    dossier && dossier.crime_summary.available_quarters.length > 0
      ? dossier.crime_summary.available_quarters
      : ["2022-Q3", "2023-Q1", "2023-Q3", "2024-Q1"];

  const anchorMonth = quarterToAnchorMonth(anchorQuarter);

  return (
    <div className="space-y-6">
      <div className="border-b border-slate-200 pb-5 dark:border-slate-800">
        <p className="text-xs font-semibold uppercase tracking-wider text-blue-700 dark:text-blue-400">
          Synchronized Longitudinal Explorer
        </p>
        <h1 className="mt-1 text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-50">
          Crime &amp; Housing Timelines
        </h1>
        <p className="mt-1.5 max-w-3xl text-sm text-slate-600 dark:text-slate-400">
          Select any Local Authority District and anchor quarter to examine
          synchronized monthly police-recorded crime trajectories against
          regional and national benchmarks alongside quarterly asylum
          accommodation trends.
        </p>
      </div>

      {/* Controls */}
      <div className="flex flex-wrap items-end gap-4 rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-[#111827]">
        <div>
          <label
            htmlFor="timeline-council"
            className="block text-xs font-semibold uppercase tracking-wider text-slate-600 dark:text-slate-400"
          >
            Local Authority
          </label>
          <select
            id="timeline-council"
            value={selectedLad}
            onChange={(e) => setSelectedLad(e.target.value)}
            className="mt-1 rounded-lg border border-slate-300 bg-slate-50 px-3 py-1.5 text-sm font-medium text-slate-900 focus:border-blue-600 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
          >
            {councils.map((c) => (
              <option key={c.lad_code} value={c.lad_code}>
                {c.lad_name} ({c.region})
              </option>
            ))}
          </select>
        </div>

        <div>
          <label
            htmlFor="timeline-anchor"
            className="block text-xs font-semibold uppercase tracking-wider text-slate-600 dark:text-slate-400"
          >
            Anchor Quarter
          </label>
          <select
            id="timeline-anchor"
            value={anchorQuarter}
            onChange={(e) => setAnchorQuarter(e.target.value)}
            className="mt-1 rounded-lg border border-slate-300 bg-slate-50 px-3 py-1.5 text-sm font-medium text-slate-900 focus:border-blue-600 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
          >
            {availableQuarters.map((q) => (
              <option key={q} value={q}>
                {q}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label
            htmlFor="timeline-window"
            className="block text-xs font-semibold uppercase tracking-wider text-slate-600 dark:text-slate-400"
          >
            Window
          </label>
          <select
            id="timeline-window"
            value={windowMonths}
            onChange={(e) => setWindowMonths(Number(e.target.value))}
            className="mt-1 rounded-lg border border-slate-300 bg-slate-50 px-3 py-1.5 text-sm font-medium text-slate-900 focus:border-blue-600 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
          >
            {[6, 12, 18, 24].map((m) => (
              <option key={m} value={m}>
                ±{m} months
              </option>
            ))}
          </select>
        </div>

        {selectedLad && (
          <Link
            href={`/council/${encodeURIComponent(selectedLad)}`}
            className="ml-auto inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-800 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:hover:bg-slate-700"
          >
            <span>Open full dossier</span>
            <ExternalLink className="h-3.5 w-3.5 text-blue-700 dark:text-blue-400" />
          </Link>
        )}
      </div>

      {error && <ErrorBanner message={error} onRetry={loadTimelineData} />}

      {beforeAfter && dossier && (
        <>
          <div className="flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50/70 p-4 text-xs text-amber-950 dark:border-amber-500/30 dark:bg-amber-950/40 dark:text-amber-200">
            <AlertCircle
              className="mt-0.5 h-4 w-4 shrink-0 text-amber-700 dark:text-amber-400"
              aria-hidden="true"
            />
            <p className="leading-relaxed">
              <strong className="font-semibold">Methodology note: </strong>
              {beforeAfter.statistical_caveat}
            </p>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <ChartCard
              title={`${beforeAfter.lad_name}: Monthly Crime Rate per 1,000`}
              subtitle={`Synchronized ${windowMonths}-month window around ${anchorQuarter} vs regional and national averages.`}
              citations={beforeAfter.citations}
              exportDataset="local_crime"
            >
              <div className="h-80 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart
                    data={beforeAfter.monthly_series}
                    margin={{ top: 10, right: 16, bottom: 8, left: 0 }}
                  >
                    <CartesianGrid
                      strokeDasharray="3 3"
                      vertical={false}
                      stroke={chartTheme.gridStroke}
                    />
                    <XAxis
                      dataKey="year_month"
                      tick={{ fontSize: 11, fill: chartTheme.axisTick }}
                    />
                    <YAxis tick={{ fontSize: 11, fill: chartTheme.axisTick }} />
                    <Tooltip
                      formatter={(v: number) => [`${v.toFixed(2)} / 1,000`]}
                      contentStyle={tooltipStyle}
                    />
                    <Legend wrapperStyle={{ fontSize: "12px" }} />
                    {anchorMonth && (
                      <ReferenceLine
                        x={anchorMonth}
                        stroke="#d97706"
                        strokeDasharray="4 4"
                      />
                    )}
                    <Line
                      type="monotone"
                      dataKey="local_rate_per_1000"
                      name={beforeAfter.lad_name}
                      stroke={CHART_PALETTE.navy}
                      strokeWidth={2.5}
                      dot={false}
                    />
                    <Line
                      type="monotone"
                      dataKey="regional_rate_per_1000"
                      name={`${beforeAfter.region} Avg`}
                      stroke={CHART_PALETTE.teal}
                      strokeWidth={2}
                      strokeDasharray="5 3"
                      dot={false}
                    />
                    <Line
                      type="monotone"
                      dataKey="national_rate_per_1000"
                      name="National Avg"
                      stroke={CHART_PALETTE.slate}
                      strokeWidth={2}
                      strokeDasharray="2 2"
                      dot={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>

            <ChartCard
              title={`${dossier.council.lad_name}: Quarterly Asylum Support`}
              subtitle={`Dispersed vs contingency hotel occupancy. Licensed HMO density: ${dossier.housing_hmo.hmo_per_1000.toFixed(
                2
              )} per 1,000.`}
              citation={dossier.asylum_support.citation}
              exportDataset="asylum_support"
            >
              <div className="h-80 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={dossier.asylum_support.quarterly_history}
                    margin={{ top: 10, right: 16, bottom: 8, left: 0 }}
                  >
                    <CartesianGrid
                      strokeDasharray="3 3"
                      vertical={false}
                      stroke={chartTheme.gridStroke}
                    />
                    <XAxis
                      dataKey="quarter"
                      tick={{ fontSize: 11, fill: chartTheme.axisTick }}
                    />
                    <YAxis
                      tick={{ fontSize: 11, fill: chartTheme.axisTick }}
                      tickFormatter={(v: number) => formatNumber(v)}
                    />
                    <Tooltip
                      formatter={(v: number) => formatNumber(v)}
                      contentStyle={tooltipStyle}
                    />
                    <Legend wrapperStyle={{ fontSize: "12px" }} />
                    <ReferenceLine
                      x={anchorQuarter}
                      stroke="#d97706"
                      strokeDasharray="4 4"
                    />
                    <Bar
                      dataKey="dispersed"
                      name="Dispersed"
                      stackId="a"
                      fill={CHART_PALETTE.navy}
                    />
                    <Bar
                      dataKey="contingency_hotel"
                      name="Contingency Hotel"
                      stackId="a"
                      fill={CHART_PALETTE.ochre}
                      radius={[4, 4, 0, 0]}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>
          </div>

          <ChartCard
            title="Category-Level Before vs After Crime Deltas"
            subtitle={`Comparison of mean monthly rates per 1,000 residents (${windowMonths}m before vs ${windowMonths}m after ${anchorQuarter}).`}
            citations={beforeAfter.citations}
            exportDataset="local_crime"
          >
            <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800">
              <table className="min-w-full divide-y divide-slate-200 text-xs dark:divide-slate-800">
                <thead className="bg-slate-50 font-semibold uppercase tracking-wider text-slate-600 dark:bg-slate-900/80 dark:text-slate-400">
                  <tr>
                    <th className="px-4 py-2.5 text-left">Crime Category</th>
                    <th className="px-4 py-2.5 text-right">Local Before</th>
                    <th className="px-4 py-2.5 text-right">Local After</th>
                    <th className="px-4 py-2.5 text-right">Local Delta</th>
                    <th className="px-4 py-2.5 text-right">National Delta</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 bg-white dark:divide-slate-800/80 dark:bg-[#111827]">
                  {beforeAfter.by_category.map((row) => (
                    <tr
                      key={row.crime_category}
                      className="hover:bg-slate-50 dark:hover:bg-slate-800/50"
                    >
                      <td className="px-4 py-2.5 font-medium capitalize text-slate-900 dark:text-slate-100">
                        {row.crime_category.replace(/-/g, " ")}
                      </td>
                      <td className="px-4 py-2.5 text-right tabular-nums text-slate-700 dark:text-slate-300">
                        {row.before_local_rate_per_1000.toFixed(2)}
                      </td>
                      <td className="px-4 py-2.5 text-right tabular-nums text-slate-700 dark:text-slate-300">
                        {row.after_local_rate_per_1000.toFixed(2)}
                      </td>
                      <td className="px-4 py-2.5 text-right tabular-nums font-semibold text-slate-900 dark:text-slate-100">
                        {formatSignedDelta(
                          row.after_local_rate_per_1000 -
                            row.before_local_rate_per_1000,
                          2
                        )}
                      </td>
                      <td className="px-4 py-2.5 text-right tabular-nums text-slate-600 dark:text-slate-400">
                        {formatSignedDelta(
                          row.after_national_rate_per_1000 -
                            row.before_national_rate_per_1000,
                          2
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </ChartCard>
        </>
      )}
    </div>
  );
}
