"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Area,
  AreaChart,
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
import { getOverview } from "@/lib/api";
import type { OverviewResponse } from "@/lib/types";
import { CHART_PALETTE, formatCurrencyGBP, formatNumber } from "@/lib/utils";
import { ChartCard } from "@/components/ChartCard";
import { ErrorBanner, PageLoadingSkeleton } from "@/components/StatusStates";
import { useTheme } from "@/components/ThemeProvider";
import { UnpublishedBadge } from "@/components/UnpublishedBadge";

export default function CostsAndPipelinePage() {
  const { chartTheme } = useTheme();
  const [data, setData] = useState<OverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await getOverview();
      setData(res);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to load fiscal & asylum pipeline data."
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
      <PageLoadingSkeleton title="Loading fiscal accounts & asylum pipeline..." />
    );
  }

  if (error || !data) {
    return (
      <ErrorBanner
        message={error || "No fiscal data returned."}
        onRetry={loadData}
      />
    );
  }

  const tooltipStyle = {
    borderRadius: "8px",
    borderColor: chartTheme.tooltipBorder,
    backgroundColor: chartTheme.tooltipBg,
    color: chartTheme.tooltipText,
    fontSize: "12px",
  };

  const { fiscal, asylum_pipeline } = data;

  return (
    <div className="space-y-6">
      <div className="border-b border-slate-200 pb-5 dark:border-slate-800">
        <p className="text-xs font-semibold uppercase tracking-wider text-blue-700 dark:text-blue-400">
          Public Accounts &amp; Casework Operations
        </p>
        <h1 className="mt-1 text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-50">
          Costs &amp; Asylum Pipeline
        </h1>
        <p className="mt-1.5 max-w-3xl text-sm text-slate-600 dark:text-slate-400">
          Audited Home Office Annual Report &amp; Accounts asylum expenditure,
          FCDO Statistics on International Development in-donor refugee ODA, and
          quarterly Home Office asylum applications, decisions, backlog, and
          returns.
        </p>
      </div>

      {/* KPI Strip */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-[#111827]">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
            Home Office Asylum Spend ({fiscal.latest_year ?? "—"})
          </p>
          <p className="mt-1.5 text-2xl font-bold text-blue-700 dark:text-blue-400 tabular-nums">
            {formatCurrencyGBP(fiscal.home_office_asylum_spend_gbp_m)}
          </p>
          <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400">
            Home Office Annual Report &amp; Accounts
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-[#111827]">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
            FCDO ODA In-Donor Refugee ({fiscal.latest_year ?? "—"})
          </p>
          <p className="mt-1.5 text-2xl font-bold text-amber-800 dark:text-amber-400 tabular-nums">
            {formatCurrencyGBP(fiscal.fcdo_oda_in_donor_refugee_gbp_m)}
          </p>
          <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400">
            OECD-DAC eligible first-year refugee costs
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-[#111827]">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
            Backlog Awaiting Decision
          </p>
          <p className="mt-1.5 text-2xl font-bold text-slate-900 dark:text-slate-50 tabular-nums">
            {formatNumber(asylum_pipeline.total_backlog)}
          </p>
          <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400">
            As of {asylum_pipeline.latest_quarter ?? "—"} (Asy_D03)
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-[#111827]">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
            YTD Enforced &amp; Voluntary Returns
          </p>
          <p className="mt-1.5 text-2xl font-bold text-teal-700 dark:text-teal-400 tabular-nums">
            {formatNumber(
              asylum_pipeline.ytd_enforced_returns +
                asylum_pipeline.ytd_voluntary_returns
            )}
          </p>
          <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400 tabular-nums">
            {formatNumber(asylum_pipeline.ytd_enforced_returns)} enforced ·{" "}
            {formatNumber(asylum_pipeline.ytd_voluntary_returns)} voluntary
          </p>
        </div>
      </div>

      {/* Fiscal Accounts Chart */}
      <ChartCard
        title="Home Office Asylum Expenditure vs FCDO ODA In-Donor Refugee Costs (£m)"
        subtitle="Annual audited totals across financial/calendar reporting years. Note: OECD-DAC ODA rules allow eligible first-year Home Office asylum costs to be counted as ODA; the two series overlap and must not be added together."
        citations={fiscal.citations}
        exportDataset="fiscal_and_context"
      >
        <div className="h-80 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={fiscal.annual_series}
              margin={{ top: 10, right: 20, bottom: 8, left: 4 }}
            >
              <CartesianGrid
                strokeDasharray="3 3"
                vertical={false}
                stroke={chartTheme.gridStroke}
              />
              <XAxis
                dataKey="year"
                tick={{ fontSize: 11, fill: chartTheme.axisTick }}
              />
              <YAxis
                tick={{ fontSize: 11, fill: chartTheme.axisTick }}
                tickFormatter={(v: number) => `£${formatNumber(v)}m`}
              />
              <Tooltip
                formatter={(v: number) => formatCurrencyGBP(v)}
                contentStyle={tooltipStyle}
              />
              <Legend wrapperStyle={{ fontSize: "12px" }} />
              <Bar
                dataKey="home_office_asylum_spend_gbp_m"
                name="Home Office Asylum Spend (£m)"
                fill={CHART_PALETTE.navy}
                radius={[4, 4, 0, 0]}
              />
              <Bar
                dataKey="fcdo_oda_in_donor_refugee_gbp_m"
                name="FCDO ODA In-Donor Refugee (£m)"
                fill={CHART_PALETTE.ochre}
                radius={[4, 4, 0, 0]}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </ChartCard>

      {/* Per-Hotel Commercial Invoices Unpublished Notice */}
      <div className="grid gap-3 md:grid-cols-2">
        {fiscal.unpublished_fields && fiscal.unpublished_fields.length > 0 ? (
          fiscal.unpublished_fields.map((item, idx) => (
            <UnpublishedBadge key={idx} metric={item} />
          ))
        ) : (
          <UnpublishedBadge
            label="Per-Hotel Commercial Contract Invoices"
            reason="Individual contingency hotel commercial invoices, supplier margins, and per-property nightly rates are not published in official UK government datasets due to commercial confidentiality."
          />
        )}
      </div>

      {/* Pipeline Charts */}
      <div className="grid gap-6 lg:grid-cols-2">
        <ChartCard
          title="Asylum Applications, Initial Grants & Refusals"
          subtitle="Quarterly Home Office Immigration System Statistics (Asy_D01 / Asy_D02)."
          citation={asylum_pipeline.citation}
          exportDataset="asylum_pipeline"
        >
          <div className="h-80 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart
                data={asylum_pipeline.quarterly_series}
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
                  formatter={(v: number) => formatNumber(v)}
                  contentStyle={tooltipStyle}
                />
                <Legend wrapperStyle={{ fontSize: "12px" }} />
                <Line
                  type="monotone"
                  dataKey="applications"
                  name="Applications"
                  stroke={CHART_PALETTE.navy}
                  strokeWidth={2.5}
                  dot={false}
                />
                <Line
                  type="monotone"
                  dataKey="initial_grants"
                  name="Initial Grants"
                  stroke={CHART_PALETTE.teal}
                  strokeWidth={2}
                  dot={false}
                />
                <Line
                  type="monotone"
                  dataKey="initial_refusals"
                  name="Initial Refusals"
                  stroke={CHART_PALETTE.ochre}
                  strokeWidth={2}
                  dot={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>

        <ChartCard
          title="Backlog Awaiting Initial Decision & Returns"
          subtitle="Quarterly work-in-progress backlog (Asy_D03) alongside enforced and voluntary returns (Ret_D01)."
          citation={asylum_pipeline.citation}
          exportDataset="asylum_pipeline"
        >
          <div className="h-80 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart
                data={asylum_pipeline.quarterly_series}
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
                  formatter={(v: number) => formatNumber(v)}
                  contentStyle={tooltipStyle}
                />
                <Legend wrapperStyle={{ fontSize: "12px" }} />
                <Area
                  type="monotone"
                  dataKey="backlog_awaiting_decision"
                  name="Backlog Awaiting Decision"
                  stroke={CHART_PALETTE.plum}
                  fill={CHART_PALETTE.plum}
                  fillOpacity={0.18}
                  strokeWidth={2}
                />
                <Area
                  type="monotone"
                  dataKey="enforced_returns"
                  name="Enforced Returns"
                  stroke={CHART_PALETTE.navy}
                  fill={CHART_PALETTE.navy}
                  fillOpacity={0.16}
                  strokeWidth={2}
                />
                <Area
                  type="monotone"
                  dataKey="voluntary_returns"
                  name="Voluntary Returns"
                  stroke={CHART_PALETTE.teal}
                  fill={CHART_PALETTE.teal}
                  fillOpacity={0.16}
                  strokeWidth={2}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>
      </div>
    </div>
  );
}
