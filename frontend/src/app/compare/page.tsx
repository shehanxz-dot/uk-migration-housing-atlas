"use client";

import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Plus, X } from "lucide-react";
import { compareCouncils, getCouncilsPage } from "@/lib/api";
import {
  isUnpublishedMetric,
  type CompareResponse,
  type MapSummaryCouncil,
} from "@/lib/types";
import { CHART_PALETTE, CHART_SERIES_COLORS, formatNumber } from "@/lib/utils";
import { ChartCard } from "@/components/ChartCard";
import { ErrorBanner, PageLoadingSkeleton } from "@/components/StatusStates";
import { useTheme } from "@/components/ThemeProvider";
import { UnpublishedBadge } from "@/components/UnpublishedBadge";

function CompareAreasInner() {
  const searchParams = useSearchParams();
  const { chartTheme } = useTheme();

  const [allCouncils, setAllCouncils] = useState<MapSummaryCouncil[]>([]);
  const [selectedLads, setSelectedLads] = useState<string[]>([]);
  const [comparison, setComparison] = useState<CompareResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [pickerLad, setPickerLad] = useState("");

  useEffect(() => {
    let active = true;
    getCouncilsPage({ limit: 500, sort_by: "lad_name", sort_dir: "asc" })
      .then((res) => {
        if (!active) return;
        setAllCouncils(res.items);
        const paramLads = searchParams.get("lads");
        if (paramLads) {
          const parsed = paramLads
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean)
            .slice(0, 4);
          if (parsed.length > 0) {
            setSelectedLads(parsed);
            return;
          }
        }
        const preferred = ["E09000033", "E08000003", "S12000049"].filter((id) =>
          res.items.some((c) => c.lad_code === id)
        );
        const defaults =
          preferred.length > 0
            ? preferred
            : res.items.slice(0, 3).map((c) => c.lad_code);
        setSelectedLads(defaults);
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
  }, [searchParams]);

  const loadComparison = useCallback(async (lads: string[]) => {
    if (lads.length === 0) {
      setComparison(null);
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const res = await compareCouncils(lads);
      setComparison(res);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to compare councils."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (selectedLads.length > 0) {
      loadComparison(selectedLads);
    }
  }, [selectedLads, loadComparison]);

  const addCouncil = () => {
    if (!pickerLad || selectedLads.includes(pickerLad)) return;
    if (selectedLads.length >= 4) return;
    setSelectedLads((prev) => [...prev, pickerLad]);
    setPickerLad("");
  };

  const removeCouncil = (code: string) => {
    setSelectedLads((prev) => prev.filter((c) => c !== code));
  };

  const perCapitaChartData = useMemo(() => {
    if (!comparison) return [];
    return comparison.councils.map((c) => ({
      name: c.lad_name,
      asylum_per_1000: Number(c.asylum_support_per_1000.toFixed(2)),
      hmo_per_1000: Number(c.hmo_per_1000.toFixed(2)),
      crime_per_1000: Number((c.crime_rate_per_1000_latest_12m ?? 0).toFixed(1)),
    }));
  }, [comparison]);

  const asylumTrajectoryData = useMemo(() => {
    if (!comparison || comparison.councils.length === 0) return [];
    const byQuarter = new Map<string, Record<string, string | number>>();
    for (const c of comparison.councils) {
      for (const pt of c.asylum_trajectory) {
        const existing = byQuarter.get(pt.quarter) || { quarter: pt.quarter };
        existing[c.lad_code] = Number(pt.per_1000.toFixed(2));
        byQuarter.set(pt.quarter, existing);
      }
    }
    return Array.from(byQuarter.values()).sort((a, b) =>
      String(a.quarter).localeCompare(String(b.quarter))
    );
  }, [comparison]);

  if (loading && !comparison) {
    return <PageLoadingSkeleton title="Loading side-by-side comparison..." />;
  }

  const tooltipStyle = {
    borderRadius: "8px",
    borderColor: chartTheme.tooltipBorder,
    backgroundColor: chartTheme.tooltipBg,
    color: chartTheme.tooltipText,
    fontSize: "12px",
  };

  return (
    <div className="space-y-6">
      <div className="border-b border-slate-200 pb-5 dark:border-slate-800">
        <p className="text-xs font-semibold uppercase tracking-wider text-blue-700 dark:text-blue-400">
          Side-by-Side Benchmarking
        </p>
        <h1 className="mt-1 text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-50">
          Compare UK Local Authorities
        </h1>
        <p className="mt-1.5 max-w-3xl text-sm text-slate-600 dark:text-slate-400">
          Compare up to 4 UK councils on population-normalized per-1,000 metrics
          for asylum support, licensed HMOs, recorded crime, and local baseline
          indicators.
        </p>
      </div>

      {/* Selector Bar */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-[#111827]">
        <div className="flex flex-wrap items-center gap-2">
          {selectedLads.map((code, idx) => {
            const found = allCouncils.find((c) => c.lad_code === code);
            return (
              <span
                key={code}
                className="inline-flex items-center gap-2 rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-semibold text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              >
                <span
                  className="h-2.5 w-2.5 rounded-full"
                  style={{
                    backgroundColor:
                      CHART_SERIES_COLORS[idx % CHART_SERIES_COLORS.length],
                  }}
                />
                <span>{found ? found.lad_name : code}</span>
                <button
                  type="button"
                  onClick={() => removeCouncil(code)}
                  className="rounded-full p-0.5 text-slate-400 hover:bg-slate-200 hover:text-slate-700 dark:hover:bg-slate-700 dark:hover:text-slate-100"
                  aria-label={`Remove ${found ? found.lad_name : code}`}
                >
                  <X className="h-3 w-3" />
                </button>
              </span>
            );
          })}

          {selectedLads.length < 4 && (
            <div className="flex items-center gap-2">
              <select
                value={pickerLad}
                onChange={(e) => setPickerLad(e.target.value)}
                aria-label="Add council to comparison"
                className="rounded-lg border border-slate-300 bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-slate-800 focus:border-blue-600 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
              >
                <option value="">Select council to add...</option>
                {allCouncils
                  .filter((c) => !selectedLads.includes(c.lad_code))
                  .map((c) => (
                    <option key={c.lad_code} value={c.lad_code}>
                      {c.lad_name} ({c.nation})
                    </option>
                  ))}
              </select>
              <button
                type="button"
                onClick={addCouncil}
                disabled={!pickerLad}
                className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-blue-700 disabled:opacity-40 dark:bg-blue-600 dark:hover:bg-blue-500"
              >
                <Plus className="h-3.5 w-3.5" />
                <span>Add</span>
              </button>
            </div>
          )}
        </div>
      </div>

      {error && (
        <ErrorBanner
          message={error}
          onRetry={() => loadComparison(selectedLads)}
        />
      )}

      {comparison && comparison.missing_lads.length > 0 && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900 dark:border-amber-500/30 dark:bg-amber-950/40 dark:text-amber-200">
          Unknown LAD codes ignored:{" "}
          <span className="font-mono font-semibold">
            {comparison.missing_lads.join(", ")}
          </span>
        </div>
      )}

      {comparison && comparison.councils.length > 0 && (
        <>
          <div className="grid gap-6 lg:grid-cols-2">
            <ChartCard
              title="Asylum Support & Licensed HMOs per 1,000 Residents"
              subtitle="Normalized per-capita comparison across selected local authorities."
              citations={comparison.citations}
              exportDataset="asylum_support"
            >
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={perCapitaChartData}
                    margin={{ top: 8, right: 16, bottom: 8, left: 0 }}
                  >
                    <CartesianGrid
                      strokeDasharray="3 3"
                      vertical={false}
                      stroke={chartTheme.gridStroke}
                    />
                    <XAxis
                      dataKey="name"
                      tick={{ fontSize: 11, fill: chartTheme.axisTickStrong }}
                    />
                    <YAxis tick={{ fontSize: 11, fill: chartTheme.axisTick }} />
                    <Tooltip contentStyle={tooltipStyle} />
                    <Legend wrapperStyle={{ fontSize: "12px" }} />
                    <Bar
                      dataKey="asylum_per_1000"
                      name="Asylum Support / 1,000"
                      fill={CHART_PALETTE.navy}
                      radius={[4, 4, 0, 0]}
                    />
                    <Bar
                      dataKey="hmo_per_1000"
                      name="Licensed HMOs / 1,000"
                      fill={CHART_PALETTE.teal}
                      radius={[4, 4, 0, 0]}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>

            <ChartCard
              title="Quarterly Asylum Support Trajectory (per 1,000)"
              subtitle="Overlaid Home Office Asy_D11 quarterly rates per 1,000 residents."
              citations={comparison.citations}
              exportDataset="asylum_support"
            >
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart
                    data={asylumTrajectoryData}
                    margin={{ top: 8, right: 16, bottom: 8, left: 0 }}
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
                    <YAxis tick={{ fontSize: 11, fill: chartTheme.axisTick }} />
                    <Tooltip contentStyle={tooltipStyle} />
                    <Legend wrapperStyle={{ fontSize: "12px" }} />
                    {comparison.councils.map((c, idx) => (
                      <Line
                        key={c.lad_code}
                        type="monotone"
                        dataKey={c.lad_code}
                        name={c.lad_name}
                        stroke={
                          CHART_SERIES_COLORS[idx % CHART_SERIES_COLORS.length]
                        }
                        strokeWidth={2.25}
                        dot={false}
                      />
                    ))}
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>
          </div>

          <ChartCard
            title="Side-by-Side Metrics Matrix"
            subtitle="All metrics normalized per 1,000 residents. Non-England councils display an explicit unpublished badge for English IMD."
            citations={comparison.citations}
            exportDataset="local_authorities"
          >
            <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800">
              <table className="min-w-full divide-y divide-slate-200 text-xs dark:divide-slate-800">
                <thead className="bg-slate-50 font-semibold uppercase tracking-wider text-slate-600 dark:bg-slate-900/80 dark:text-slate-400">
                  <tr>
                    <th className="px-4 py-3 text-left">Indicator</th>
                    {comparison.councils.map((c) => (
                      <th key={c.lad_code} className="px-4 py-3 text-right">
                        <Link
                          href={`/council/${encodeURIComponent(c.lad_code)}`}
                          className="text-slate-900 hover:text-blue-700 dark:text-slate-100 dark:hover:text-blue-400"
                        >
                          {c.lad_name}
                        </Link>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 bg-white dark:divide-slate-800/80 dark:bg-[#111827]">
                  <tr>
                    <td className="px-4 py-2.5 font-medium text-slate-700 dark:text-slate-300">
                      ONS Population
                    </td>
                    {comparison.councils.map((c) => (
                      <td
                        key={c.lad_code}
                        className="px-4 py-2.5 text-right tabular-nums text-slate-900 dark:text-slate-100"
                      >
                        {formatNumber(c.population)}
                      </td>
                    ))}
                  </tr>
                  <tr>
                    <td className="px-4 py-2.5 font-medium text-slate-700 dark:text-slate-300">
                      Asylum Support per 1,000
                    </td>
                    {comparison.councils.map((c) => (
                      <td
                        key={c.lad_code}
                        className="px-4 py-2.5 text-right tabular-nums font-semibold text-blue-700 dark:text-blue-400"
                      >
                        {c.asylum_support_per_1000.toFixed(2)}
                      </td>
                    ))}
                  </tr>
                  <tr>
                    <td className="px-4 py-2.5 font-medium text-slate-700 dark:text-slate-300">
                      Contingency Hotel / Dispersed
                    </td>
                    {comparison.councils.map((c) => (
                      <td
                        key={c.lad_code}
                        className="px-4 py-2.5 text-right tabular-nums text-slate-700 dark:text-slate-300"
                      >
                        {formatNumber(c.contingency_hotel_count)} /{" "}
                        {formatNumber(c.dispersed_count)}
                      </td>
                    ))}
                  </tr>
                  <tr>
                    <td className="px-4 py-2.5 font-medium text-slate-700 dark:text-slate-300">
                      Licensed HMOs per 1,000
                    </td>
                    {comparison.councils.map((c) => (
                      <td
                        key={c.lad_code}
                        className="px-4 py-2.5 text-right tabular-nums font-semibold text-teal-700 dark:text-teal-400"
                      >
                        {c.hmo_per_1000.toFixed(2)}
                      </td>
                    ))}
                  </tr>
                  <tr>
                    <td className="px-4 py-2.5 font-medium text-slate-700 dark:text-slate-300">
                      HMO Bed / Occupant Capacity
                    </td>
                    {comparison.councils.map((c) => (
                      <td
                        key={c.lad_code}
                        className="px-4 py-2.5 text-right tabular-nums text-slate-700 dark:text-slate-300"
                      >
                        {formatNumber(c.hmo_bed_capacity)}
                      </td>
                    ))}
                  </tr>
                  <tr>
                    <td className="px-4 py-2.5 font-medium text-slate-700 dark:text-slate-300">
                      Crime Rate (Latest 12m per 1,000)
                    </td>
                    {comparison.councils.map((c) => (
                      <td
                        key={c.lad_code}
                        className="px-4 py-2.5 text-right tabular-nums font-semibold text-amber-800 dark:text-amber-400"
                      >
                        {c.crime_rate_per_1000_latest_12m !== null
                          ? c.crime_rate_per_1000_latest_12m.toFixed(1)
                          : "—"}
                      </td>
                    ))}
                  </tr>
                  <tr>
                    <td className="px-4 py-2.5 font-medium text-slate-700 dark:text-slate-300">
                      Homelessness Owed Duty / 1,000
                    </td>
                    {comparison.councils.map((c) => (
                      <td
                        key={c.lad_code}
                        className="px-4 py-2.5 text-right tabular-nums text-slate-700 dark:text-slate-300"
                      >
                        {c.homelessness_owed_duty_per_1000 !== null
                          ? c.homelessness_owed_duty_per_1000.toFixed(2)
                          : "—"}
                      </td>
                    ))}
                  </tr>
                  <tr>
                    <td className="px-4 py-2.5 font-medium text-slate-700 dark:text-slate-300">
                      English IMD Decile
                    </td>
                    {comparison.councils.map((c) => (
                      <td
                        key={c.lad_code}
                        className="px-4 py-2.5 text-right tabular-nums text-slate-700 dark:text-slate-300"
                      >
                        {isUnpublishedMetric(c.imd_decile) ? (
                          <UnpublishedBadge metric={c.imd_decile} compact />
                        ) : c.imd_decile !== null ? (
                          `Decile ${c.imd_decile}`
                        ) : (
                          "—"
                        )}
                      </td>
                    ))}
                  </tr>
                  <tr>
                    <td className="px-4 py-2.5 font-medium text-slate-700 dark:text-slate-300">
                      GP Patients per FTE Doctor
                    </td>
                    {comparison.councils.map((c) => (
                      <td
                        key={c.lad_code}
                        className="px-4 py-2.5 text-right tabular-nums text-slate-700 dark:text-slate-300"
                      >
                        {isUnpublishedMetric(c.gp_patients_per_fte_doctor) ? (
                          <UnpublishedBadge
                            metric={c.gp_patients_per_fte_doctor}
                            compact
                          />
                        ) : (
                          formatNumber(c.gp_patients_per_fte_doctor)
                        )}
                      </td>
                    ))}
                  </tr>
                </tbody>
              </table>
            </div>
          </ChartCard>
        </>
      )}
    </div>
  );
}

export default function CompareAreasPage() {
  return (
    <Suspense
      fallback={<PageLoadingSkeleton title="Loading comparison tool..." />}
    >
      <CompareAreasInner />
    </Suspense>
  );
}
