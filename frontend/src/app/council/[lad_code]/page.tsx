"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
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
import {
  AlertCircle,
  ArrowLeft,
  Building2,
  GitCompareArrows,
  Home,
  Info,
  ShieldCheck,
  TrendingUp,
  Users,
} from "lucide-react";
import { getCouncilBeforeAfter, getCouncilDossier } from "@/lib/api";
import {
  isUnpublishedMetric,
  type BeforeAfterResponse,
  type CouncilDossierResponse,
} from "@/lib/types";
import {
  CHART_PALETTE,
  cn,
  formatNumber,
  formatPercent,
  formatSignedDelta,
} from "@/lib/utils";
import { ChartCard } from "@/components/ChartCard";
import { ErrorBanner, PageLoadingSkeleton } from "@/components/StatusStates";
import { useTheme } from "@/components/ThemeProvider";
import { UnpublishedBadge } from "@/components/UnpublishedBadge";

type DossierTab = "asylum" | "housing" | "crime" | "baseline";

const TABS: { id: DossierTab; label: string; icon: typeof Users }[] = [
  { id: "asylum", label: "Asylum & Arrivals", icon: Users },
  { id: "housing", label: "HMOs & Housing", icon: Home },
  { id: "crime", label: "Before & After Crime Analysis", icon: TrendingUp },
  { id: "baseline", label: "Local Baseline", icon: Building2 },
];

function quarterToAnchorMonth(quarter: string): string {
  const match = /^(\d{4})-Q([1-4])$/.exec(quarter);
  if (!match) return "";
  const year = match[1];
  const q = Number(match[2]);
  const month = String((q - 1) * 3 + 1).padStart(2, "0");
  return `${year}-${month}`;
}

export default function CouncilDossierPage() {
  const params = useParams<{ lad_code: string }>();
  const ladCode = decodeURIComponent(params?.lad_code || "");
  const { chartTheme } = useTheme();

  const [dossier, setDossier] = useState<CouncilDossierResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [activeTab, setActiveTab] = useState<DossierTab>("asylum");

  const [anchorQuarter, setAnchorQuarter] = useState("2023-Q3");
  const [windowMonths, setWindowMonths] = useState(12);
  const [beforeAfter, setBeforeAfter] = useState<BeforeAfterResponse | null>(
    null
  );
  const [baLoading, setBaLoading] = useState(false);
  const [baError, setBaError] = useState<string | null>(null);

  const loadDossier = useCallback(async () => {
    if (!ladCode) return;
    setLoading(true);
    setError(null);
    try {
      const res = await getCouncilDossier(ladCode);
      setDossier(res);
      if (res.crime_summary.available_quarters.length > 0) {
        const quarters = res.crime_summary.available_quarters;
        if (!quarters.includes("2023-Q3")) {
          setAnchorQuarter(quarters[Math.floor(quarters.length / 2)]);
        }
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : `Failed to load council dossier for ${ladCode}.`
      );
    } finally {
      setLoading(false);
    }
  }, [ladCode]);

  useEffect(() => {
    loadDossier();
  }, [loadDossier]);

  const loadBeforeAfter = useCallback(async () => {
    if (!ladCode || !anchorQuarter) return;
    setBaLoading(true);
    setBaError(null);
    try {
      const res = await getCouncilBeforeAfter(
        ladCode,
        anchorQuarter,
        windowMonths
      );
      setBeforeAfter(res);
    } catch (err) {
      setBaError(
        err instanceof Error
          ? err.message
          : "Failed to load before-and-after crime analysis."
      );
    } finally {
      setBaLoading(false);
    }
  }, [ladCode, anchorQuarter, windowMonths]);

  useEffect(() => {
    if (dossier) {
      loadBeforeAfter();
    }
  }, [dossier, loadBeforeAfter]);

  if (loading) {
    return (
      <PageLoadingSkeleton
        title={`Loading Local Authority Dossier (${ladCode})...`}
      />
    );
  }

  if (error || !dossier) {
    return (
      <div className="space-y-4">
        <Link
          href="/councils"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-blue-700 hover:underline dark:text-blue-400"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Council Explorer
        </Link>
        <ErrorBanner
          title={`Council ${ladCode} unavailable`}
          message={error || "Council dossier could not be loaded."}
          onRetry={loadDossier}
        />
      </div>
    );
  }

  const tooltipStyle = {
    borderRadius: "8px",
    borderColor: chartTheme.tooltipBorder,
    backgroundColor: chartTheme.tooltipBg,
    color: chartTheme.tooltipText,
    fontSize: "12px",
  };

  const { council, asylum_support, housing_hmo, baseline, crime_summary } =
    dossier;
  const anchorMonthMarker = quarterToAnchorMonth(anchorQuarter);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="space-y-3 border-b border-slate-200 pb-6 dark:border-slate-800">
        <Link
          href="/councils"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 hover:text-blue-700 dark:text-slate-400 dark:hover:text-blue-400"
        >
          <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
          <span>Back to Council Explorer</span>
        </Link>

        <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded bg-slate-900 px-2 py-0.5 font-mono text-xs font-semibold text-white dark:bg-blue-600">
                {council.lad_code}
              </span>
              <span className="text-xs font-medium text-slate-600 dark:text-slate-400">
                {council.region} · {council.nation}
              </span>
            </div>
            <h1 className="mt-1.5 text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-50 sm:text-3xl">
              {council.lad_name}
            </h1>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-400 tabular-nums">
              ONS Mid-Year Population ({council.population_year ?? "Latest"}):{" "}
              <strong className="font-semibold text-slate-900 dark:text-slate-100">
                {formatNumber(council.population)}
              </strong>
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Link
              href={`/compare?lads=${encodeURIComponent(council.lad_code)}`}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-800 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:hover:bg-slate-700"
            >
              <GitCompareArrows className="h-3.5 w-3.5 text-blue-700 dark:text-blue-400" />
              <span>Compare with other councils</span>
            </Link>
          </div>
        </div>
      </div>

      {/* Top KPI strip */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-[#111827]">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
            Asylum Support / 1,000
          </p>
          <p className="mt-1.5 text-2xl font-bold text-blue-700 dark:text-blue-400 tabular-nums">
            {asylum_support.latest_per_1000.toFixed(2)}
          </p>
          <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400 tabular-nums">
            {formatNumber(asylum_support.latest_total)} total (
            {formatNumber(asylum_support.latest_contingency_hotel)} hotel ·{" "}
            {formatNumber(asylum_support.latest_dispersed)} dispersed)
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-[#111827]">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
            Licensed HMOs / 1,000
          </p>
          <p className="mt-1.5 text-2xl font-bold text-teal-700 dark:text-teal-400 tabular-nums">
            {housing_hmo.hmo_per_1000.toFixed(2)}
          </p>
          <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400 tabular-nums">
            {formatNumber(housing_hmo.licensed_hmo_count)} licences ·{" "}
            {formatNumber(housing_hmo.total_max_occupants)} max occupants
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-[#111827]">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
            Latest 12m Crime / 1,000
          </p>
          <p className="mt-1.5 text-2xl font-bold text-amber-800 dark:text-amber-400 tabular-nums">
            {crime_summary.latest_12m_rate_per_1000 !== null
              ? crime_summary.latest_12m_rate_per_1000.toFixed(1)
              : "—"}
          </p>
          <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400 tabular-nums">
            National benchmark:{" "}
            {crime_summary.national_12m_rate_per_1000 !== null
              ? `${crime_summary.national_12m_rate_per_1000.toFixed(1)} per 1,000`
              : "—"}
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-[#111827]">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
            Homelessness Duty / 1,000
          </p>
          <p className="mt-1.5 text-2xl font-bold text-slate-900 dark:text-slate-50 tabular-nums">
            {housing_hmo.homelessness_owed_duty_per_1000 !== null
              ? housing_hmo.homelessness_owed_duty_per_1000.toFixed(2)
              : "—"}
          </p>
          <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400 tabular-nums">
            Temp. accommodation:{" "}
            {formatNumber(housing_hmo.temporary_accommodation_households)}{" "}
            households
          </p>
        </div>
      </div>

      {/* 4-Tab Bar */}
      <div
        role="tablist"
        aria-label="Council dossier sections"
        className="flex flex-wrap gap-2 border-b border-slate-200 pb-3 dark:border-slate-800"
      >
        {TABS.map((tab) => {
          const Icon = tab.icon;
          const active = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setActiveTab(tab.id)}
              className={cn(
                "inline-flex items-center gap-2 rounded-lg border px-3.5 py-2 text-xs font-semibold transition",
                active
                  ? "border-slate-900 bg-slate-900 text-white shadow-sm dark:border-blue-500 dark:bg-blue-600 dark:text-white"
                  : "border-slate-200 bg-white text-slate-700 hover:border-slate-300 hover:bg-slate-50 dark:border-slate-700 dark:bg-[#111827] dark:text-slate-300 dark:hover:bg-slate-800"
              )}
            >
              <Icon className="h-4 w-4" aria-hidden="true" />
              <span>{tab.label}</span>
            </button>
          );
        })}
      </div>

      {/* TAB 1: ASYLUM & ARRIVALS */}
      {activeTab === "asylum" && (
        <div className="grid gap-6 lg:grid-cols-2">
          <ChartCard
            title="Quarterly Supported Asylum Seekers by Accommodation Type"
            subtitle="Home Office Immigration System Statistics (Asy_D11): Contingency hotel vs dispersed accommodation."
            citation={asylum_support.citation}
            exportDataset="asylum_support"
          >
            <div className="h-80 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={asylum_support.quarterly_history}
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
                  <YAxis
                    tick={{ fontSize: 11, fill: chartTheme.axisTick }}
                    tickFormatter={(v: number) => formatNumber(v)}
                  />
                  <Tooltip
                    formatter={(value: number) => formatNumber(value)}
                    contentStyle={tooltipStyle}
                  />
                  <Legend wrapperStyle={{ fontSize: "12px" }} />
                  <Bar
                    dataKey="dispersed"
                    name="Dispersed Accommodation"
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

          <ChartCard
            title="Asylum Support Rate per 1,000 Residents"
            subtitle={`Population-normalized trajectory using ONS mid-year population (${formatNumber(
              council.population
            )}).`}
            citation={asylum_support.citation}
            exportDataset="asylum_support"
          >
            <div className="h-80 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart
                  data={asylum_support.quarterly_history}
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
                  <Tooltip
                    formatter={(value: number) => [
                      `${value.toFixed(2)} per 1,000`,
                      "Supported rate",
                    ]}
                    contentStyle={tooltipStyle}
                  />
                  <Line
                    type="monotone"
                    dataKey="per_1000"
                    name="Supported per 1,000"
                    stroke={CHART_PALETTE.teal}
                    strokeWidth={2.5}
                    dot={{ r: 3 }}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </ChartCard>
        </div>
      )}

      {/* TAB 2: HMOs & HOUSING */}
      {activeTab === "housing" && (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-[#111827]">
              <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
                Licensed HMOs
              </p>
              <p className="mt-1 text-2xl font-bold text-slate-900 dark:text-slate-50 tabular-nums">
                {formatNumber(housing_hmo.licensed_hmo_count)}
              </p>
              <p className="text-xs text-teal-700 dark:text-teal-400 font-medium tabular-nums">
                {housing_hmo.hmo_per_1000.toFixed(2)} per 1,000 residents
              </p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-[#111827]">
              <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
                Total Max Occupants
              </p>
              <p className="mt-1 text-2xl font-bold text-slate-900 dark:text-slate-50 tabular-nums">
                {formatNumber(housing_hmo.total_max_occupants)}
              </p>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Across licensed HMO stock
              </p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-[#111827]">
              <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
                Total Licensed Bedrooms
              </p>
              <p className="mt-1 text-2xl font-bold text-slate-900 dark:text-slate-50 tabular-nums">
                {formatNumber(housing_hmo.total_bedrooms)}
              </p>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Declared bed capacity
              </p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-[#111827]">
              <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
                Temp. Accommodation
              </p>
              <p className="mt-1 text-2xl font-bold text-slate-900 dark:text-slate-50 tabular-nums">
                {formatNumber(housing_hmo.temporary_accommodation_households)}
              </p>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                MHCLG statutory homelessness households
              </p>
            </div>
          </div>

          <div className="flex items-start gap-3 rounded-xl border border-teal-200 bg-teal-50/70 p-4 text-xs text-teal-950 dark:border-teal-500/30 dark:bg-teal-950/40 dark:text-teal-200">
            <ShieldCheck
              className="mt-0.5 h-4 w-4 shrink-0 text-teal-700 dark:text-teal-400"
              aria-hidden="true"
            />
            <div>
              <p className="font-semibold">UK GDPR Privacy Redaction Active</p>
              <p className="mt-0.5 text-teal-900/90 dark:text-teal-200/80">
                {housing_hmo.gdpr_notice}
              </p>
            </div>
          </div>

          <ChartCard
            title="GDPR-Redacted Licensed HMO Register Sample"
            subtitle="Public property-level licence attributes only. Personal landlord names, home addresses, emails, and phone numbers are never stored or served."
            citations={housing_hmo.citations}
            exportDataset="hmo_registers"
          >
            <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800">
              <table className="min-w-full divide-y divide-slate-200 text-xs dark:divide-slate-800">
                <thead className="bg-slate-50 font-semibold uppercase tracking-wider text-slate-600 dark:bg-slate-900/80 dark:text-slate-400">
                  <tr>
                    <th className="px-4 py-2.5 text-left">Licence Ref</th>
                    <th className="px-4 py-2.5 text-left">Property Postcode</th>
                    <th className="px-4 py-2.5 text-right">Max Occupants</th>
                    <th className="px-4 py-2.5 text-right">Max Households</th>
                    <th className="px-4 py-2.5 text-right">Bedrooms</th>
                    <th className="px-4 py-2.5 text-left">Issue Date</th>
                    <th className="px-4 py-2.5 text-left">Expiry Date</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 bg-white dark:divide-slate-800/80 dark:bg-[#111827]">
                  {housing_hmo.sample_licences.map((lic) => (
                    <tr
                      key={lic.licence_reference}
                      className="hover:bg-slate-50 dark:hover:bg-slate-800/50"
                    >
                      <td className="px-4 py-2.5 font-mono font-medium text-slate-900 dark:text-slate-100">
                        {lic.licence_reference}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-slate-700 dark:text-slate-300">
                        {lic.postcode || "—"}
                      </td>
                      <td className="px-4 py-2.5 text-right tabular-nums text-slate-800 dark:text-slate-200">
                        {formatNumber(lic.max_occupants)}
                      </td>
                      <td className="px-4 py-2.5 text-right tabular-nums text-slate-800 dark:text-slate-200">
                        {formatNumber(lic.max_households)}
                      </td>
                      <td className="px-4 py-2.5 text-right tabular-nums text-slate-800 dark:text-slate-200">
                        {formatNumber(lic.bedrooms)}
                      </td>
                      <td className="px-4 py-2.5 tabular-nums text-slate-600 dark:text-slate-400">
                        {lic.issue_date || "—"}
                      </td>
                      <td className="px-4 py-2.5 tabular-nums text-slate-600 dark:text-slate-400">
                        {lic.expiry_date || "—"}
                      </td>
                    </tr>
                  ))}
                  {housing_hmo.sample_licences.length === 0 && (
                    <tr>
                      <td
                        colSpan={7}
                        className="px-4 py-6 text-center text-slate-500 dark:text-slate-400"
                      >
                        No sample HMO licences available for this council.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </ChartCard>
        </div>
      )}

      {/* TAB 3: BEFORE & AFTER CRIME ANALYSIS */}
      {activeTab === "crime" && (
        <div className="space-y-6">
          <div className="flex flex-wrap items-end gap-4 rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-[#111827]">
            <div>
              <label
                htmlFor="anchor-quarter-select"
                className="block text-xs font-semibold uppercase tracking-wider text-slate-600 dark:text-slate-400"
              >
                Anchor Quarter
              </label>
              <select
                id="anchor-quarter-select"
                value={anchorQuarter}
                onChange={(e) => setAnchorQuarter(e.target.value)}
                className="mt-1 rounded-lg border border-slate-300 bg-slate-50 px-3 py-1.5 text-sm font-medium text-slate-900 focus:border-blue-600 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              >
                {(crime_summary.available_quarters.length > 0
                  ? crime_summary.available_quarters
                  : ["2022-Q3", "2023-Q1", "2023-Q3", "2024-Q1"]
                ).map((q) => (
                  <option key={q} value={q}>
                    {q}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="window-months-select"
                className="block text-xs font-semibold uppercase tracking-wider text-slate-600 dark:text-slate-400"
              >
                Comparison Window
              </label>
              <select
                id="window-months-select"
                value={windowMonths}
                onChange={(e) => setWindowMonths(Number(e.target.value))}
                className="mt-1 rounded-lg border border-slate-300 bg-slate-50 px-3 py-1.5 text-sm font-medium text-slate-900 focus:border-blue-600 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              >
                {[6, 12, 18, 24].map((m) => (
                  <option key={m} value={m}>
                    {m} months before vs {m} months after
                  </option>
                ))}
              </select>
            </div>

            {beforeAfter && (
              <div className="ml-auto text-xs text-slate-600 dark:text-slate-400 tabular-nums">
                Asylum support rate:{" "}
                <strong className="text-slate-900 dark:text-slate-100">
                  {beforeAfter.asylum_context.before_asylum_support_per_1000?.toFixed(
                    2
                  ) ?? "—"}
                </strong>{" "}
                before &rarr;{" "}
                <strong className="text-slate-900 dark:text-slate-100">
                  {beforeAfter.asylum_context.after_asylum_support_per_1000?.toFixed(
                    2
                  ) ?? "—"}
                </strong>{" "}
                per 1,000 after
              </div>
            )}
          </div>

          {baError && (
            <ErrorBanner message={baError} onRetry={loadBeforeAfter} />
          )}

          {baLoading && !beforeAfter ? (
            <div className="h-72 animate-pulse rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-[#111827]" />
          ) : (
            beforeAfter && (
              <>
                <div className="flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50/70 p-4 text-xs text-amber-950 dark:border-amber-500/30 dark:bg-amber-950/40 dark:text-amber-200">
                  <AlertCircle
                    className="mt-0.5 h-4 w-4 shrink-0 text-amber-700 dark:text-amber-400"
                    aria-hidden="true"
                  />
                  <div>
                    <p className="font-semibold">
                      Statistical Caveat: Correlation Does Not Imply Causation
                    </p>
                    <p className="mt-0.5 leading-relaxed text-amber-900 dark:text-amber-200/85">
                      {beforeAfter.statistical_caveat}
                    </p>
                  </div>
                </div>

                <div className="grid gap-4 sm:grid-cols-3">
                  <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-[#111827]">
                    <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                      Local Change ({council.lad_name})
                    </p>
                    <p className="mt-1.5 text-2xl font-bold text-slate-900 dark:text-slate-50 tabular-nums">
                      {formatSignedDelta(
                        beforeAfter.overall.after_local_rate_per_1000 -
                          beforeAfter.overall.before_local_rate_per_1000,
                        2,
                        " / 1k"
                      )}
                    </p>
                    <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400 tabular-nums">
                      {beforeAfter.overall.before_local_rate_per_1000.toFixed(2)}{" "}
                      &rarr;{" "}
                      {beforeAfter.overall.after_local_rate_per_1000.toFixed(2)}{" "}
                      per 1,000
                    </p>
                  </div>
                  <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-[#111827]">
                    <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                      Regional Benchmark ({council.region})
                    </p>
                    <p className="mt-1.5 text-2xl font-bold text-teal-700 dark:text-teal-400 tabular-nums">
                      {formatSignedDelta(
                        beforeAfter.overall.after_regional_rate_per_1000 -
                          beforeAfter.overall.before_regional_rate_per_1000,
                        2,
                        " / 1k"
                      )}
                    </p>
                    <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400 tabular-nums">
                      {beforeAfter.overall.before_regional_rate_per_1000.toFixed(
                        2
                      )}{" "}
                      &rarr;{" "}
                      {beforeAfter.overall.after_regional_rate_per_1000.toFixed(
                        2
                      )}{" "}
                      per 1,000
                    </p>
                  </div>
                  <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-[#111827]">
                    <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                      National Benchmark (Tracked UK)
                    </p>
                    <p className="mt-1.5 text-2xl font-bold text-slate-700 dark:text-slate-200 tabular-nums">
                      {formatSignedDelta(
                        beforeAfter.overall.after_national_rate_per_1000 -
                          beforeAfter.overall.before_national_rate_per_1000,
                        2,
                        " / 1k"
                      )}
                    </p>
                    <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400 tabular-nums">
                      {beforeAfter.overall.before_national_rate_per_1000.toFixed(
                        2
                      )}{" "}
                      &rarr;{" "}
                      {beforeAfter.overall.after_national_rate_per_1000.toFixed(
                        2
                      )}{" "}
                      per 1,000
                    </p>
                  </div>
                </div>

                <ChartCard
                  title={`Monthly Crime Rate per 1,000: Local vs Regional vs National (${anchorQuarter})`}
                  subtitle={`Synchronized ${windowMonths}-month window before and after ${anchorQuarter}.`}
                  citations={beforeAfter.citations}
                  exportDataset="local_crime"
                >
                  <div className="h-80 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart
                        data={beforeAfter.monthly_series}
                        margin={{ top: 10, right: 20, bottom: 8, left: 0 }}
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
                        <YAxis
                          tick={{ fontSize: 11, fill: chartTheme.axisTick }}
                        />
                        <Tooltip
                          formatter={(value: number) => [
                            `${value.toFixed(2)} / 1,000`,
                            undefined,
                          ]}
                          contentStyle={tooltipStyle}
                        />
                        <Legend wrapperStyle={{ fontSize: "12px" }} />
                        {anchorMonthMarker && (
                          <ReferenceLine
                            x={anchorMonthMarker}
                            stroke="#d97706"
                            strokeDasharray="4 4"
                            label={{
                              value: anchorQuarter,
                              position: "top",
                              fill: "#d97706",
                              fontSize: 11,
                            }}
                          />
                        )}
                        <Line
                          type="monotone"
                          dataKey="local_rate_per_1000"
                          name={council.lad_name}
                          stroke={CHART_PALETTE.navy}
                          strokeWidth={2.5}
                          dot={false}
                        />
                        <Line
                          type="monotone"
                          dataKey="regional_rate_per_1000"
                          name={`${council.region} Avg`}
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
                  title="Crime Category Before vs After Delta Table"
                  subtitle="Monthly mean rate per 1,000 residents by data.police.uk crime category compared against national movement."
                  citations={beforeAfter.citations}
                  exportDataset="local_crime"
                >
                  <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800">
                    <table className="min-w-full divide-y divide-slate-200 text-xs dark:divide-slate-800">
                      <thead className="bg-slate-50 font-semibold uppercase tracking-wider text-slate-600 dark:bg-slate-900/80 dark:text-slate-400">
                        <tr>
                          <th className="px-4 py-2.5 text-left">Category</th>
                          <th className="px-4 py-2.5 text-right">
                            Local Before
                          </th>
                          <th className="px-4 py-2.5 text-right">
                            Local After
                          </th>
                          <th className="px-4 py-2.5 text-right">
                            Local Delta
                          </th>
                          <th className="px-4 py-2.5 text-right">
                            National Delta
                          </th>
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
            )
          )}
        </div>
      )}

      {/* TAB 4: LOCAL BASELINE */}
      {activeTab === "baseline" && (
        <div className="space-y-6">
          <div className="grid gap-4 md:grid-cols-3">
            <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-[#111827]">
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                ONS Mid-Year Population ({council.population_year ?? "Latest"})
              </p>
              <p className="mt-2 text-2xl font-bold text-slate-900 dark:text-slate-50 tabular-nums">
                {formatNumber(council.population)}
              </p>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                {council.region} · {council.nation}
              </p>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-[#111827]">
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                English Index of Multiple Deprivation (IMD)
              </p>
              {isUnpublishedMetric(baseline.imd_decile) ? (
                <div className="mt-2">
                  <UnpublishedBadge metric={baseline.imd_decile} />
                </div>
              ) : (
                <>
                  <p className="mt-2 text-2xl font-bold text-slate-900 dark:text-slate-50 tabular-nums">
                    Decile {baseline.imd_decile ?? "—"}
                    <span className="ml-1.5 text-xs font-normal text-slate-500 dark:text-slate-400">
                      (1 = most deprived)
                    </span>
                  </p>
                  {!isUnpublishedMetric(baseline.imd_score) &&
                    baseline.imd_score !== null && (
                      <p className="mt-1 text-xs text-slate-600 dark:text-slate-400 tabular-nums">
                        Average IMD score: {baseline.imd_score.toFixed(1)}
                      </p>
                    )}
                </>
              )}
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-[#111827]">
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                NHS GP Patients per FTE Doctor
              </p>
              {isUnpublishedMetric(baseline.gp_patients_per_fte_doctor) ? (
                <div className="mt-2">
                  <UnpublishedBadge
                    metric={baseline.gp_patients_per_fte_doctor}
                  />
                </div>
              ) : (
                <>
                  <p className="mt-2 text-2xl font-bold text-slate-900 dark:text-slate-50 tabular-nums">
                    {formatNumber(baseline.gp_patients_per_fte_doctor)}
                  </p>
                  <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                    Registered patients per full-time equivalent GP
                  </p>
                </>
              )}
            </div>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <ChartCard
              title="Census 2021: Religion Baseline (%)"
              subtitle="Official ONS Nomis Census 2021 population share by religion."
              citations={baseline.citations}
              exportDataset="fiscal_and_context"
            >
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={baseline.census_2021_religion}
                    layout="vertical"
                    margin={{ top: 4, right: 20, bottom: 4, left: 20 }}
                  >
                    <CartesianGrid
                      strokeDasharray="3 3"
                      horizontal={false}
                      stroke={chartTheme.gridStroke}
                    />
                    <XAxis
                      type="number"
                      tick={{ fontSize: 11, fill: chartTheme.axisTick }}
                      tickFormatter={(v: number) => `${v}%`}
                    />
                    <YAxis
                      type="category"
                      dataKey="label"
                      width={100}
                      tick={{ fontSize: 11, fill: chartTheme.axisTickStrong }}
                    />
                    <Tooltip
                      formatter={(value: number) => [
                        formatPercent(value, 1),
                        "Share",
                      ]}
                      contentStyle={tooltipStyle}
                    />
                    <Bar
                      dataKey="pct"
                      fill={CHART_PALETTE.navy}
                      radius={[0, 4, 4, 0]}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>

            <ChartCard
              title="Census 2021: Country of Birth (%)"
              subtitle="UK-born vs Non-UK-born residents recorded in ONS Census 2021."
              citations={baseline.citations}
              exportDataset="fiscal_and_context"
            >
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={baseline.census_2021_country_of_birth}
                    margin={{ top: 8, right: 20, bottom: 8, left: 0 }}
                  >
                    <CartesianGrid
                      strokeDasharray="3 3"
                      vertical={false}
                      stroke={chartTheme.gridStroke}
                    />
                    <XAxis
                      dataKey="label"
                      tick={{ fontSize: 12, fill: chartTheme.axisTickStrong }}
                    />
                    <YAxis
                      domain={[0, 100]}
                      tick={{ fontSize: 11, fill: chartTheme.axisTick }}
                      tickFormatter={(v: number) => `${v}%`}
                    />
                    <Tooltip
                      formatter={(value: number) => [
                        formatPercent(value, 1),
                        "Share",
                      ]}
                      contentStyle={tooltipStyle}
                    />
                    <Bar
                      dataKey="pct"
                      fill={CHART_PALETTE.teal}
                      radius={[4, 4, 0, 0]}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>
          </div>

          {baseline.unpublished_metrics.length > 0 && (
            <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-[#111827]">
              <div className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-slate-100">
                <Info
                  className="h-4 w-4 text-amber-700 dark:text-amber-400"
                  aria-hidden="true"
                />
                <span>Unpublished Local Records</span>
              </div>
              <div className="mt-3 grid gap-3 md:grid-cols-2">
                {baseline.unpublished_metrics.map((m, idx) => (
                  <UnpublishedBadge key={idx} metric={m} />
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
