"use client";

import { useCallback, useEffect, useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ArrowRight, ShieldAlert } from "lucide-react";
import { getOverview } from "@/lib/api";
import type { BreakdownItem, OverviewResponse } from "@/lib/types";
import {
  CHART_PALETTE,
  CHART_SERIES_COLORS,
  formatCurrencyGBP,
  formatNumber,
} from "@/lib/utils";
import { ChartCard } from "@/components/ChartCard";
import { ErrorBanner, PageLoadingSkeleton } from "@/components/StatusStates";
import { useTheme } from "@/components/ThemeProvider";
import { UnpublishedBadge } from "@/components/UnpublishedBadge";

const UkChoroplethMap = dynamic(
  () =>
    import("@/components/UkChoroplethMap").then((m) => m.UkChoroplethMap),
  {
    ssr: false,
    loading: () => (
      <div
        className="h-[460px] w-full animate-pulse rounded-lg border border-slate-200 bg-slate-100 dark:border-slate-800 dark:bg-slate-900"
        aria-label="Loading UK Choropleth Map"
      />
    ),
  }
);

function getBreakdownLabel(item: BreakdownItem): string {
  return item.label || "Other";
}

interface KpiSparklineCardProps {
  label: string;
  value: string;
  subtext: string;
  sparkData: { x: string; y: number }[];
  color: string;
  href?: string;
}

function KpiSparklineCard({
  label,
  value,
  subtext,
  sparkData,
  color,
  href,
}: KpiSparklineCardProps) {
  const inner = (
    <div className="flex h-full flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-slate-300 dark:border-slate-800 dark:bg-[#111827] dark:hover:border-slate-700">
      <div>
        <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
          {label}
        </p>
        <p className="mt-2 text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-50 tabular-nums">
          {value}
        </p>
        <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
          {subtext}
        </p>
      </div>
      {sparkData.length > 1 && (
        <div className="mt-3 h-12 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart
              data={sparkData}
              margin={{ top: 2, right: 0, bottom: 0, left: 0 }}
            >
              <Area
                type="monotone"
                dataKey="y"
                stroke={color}
                strokeWidth={2}
                fill={color}
                fillOpacity={0.16}
                isAnimationActive={false}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );

  if (href) {
    return (
      <Link href={href} className="block h-full">
        {inner}
      </Link>
    );
  }
  return inner;
}

export default function NationalOverviewPage() {
  const { chartTheme } = useTheme();
  const [data, setData] = useState<OverviewResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await getOverview();
      setData(res);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load national overview."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  if (loading) {
    return <PageLoadingSkeleton title="Loading UK national statistics..." />;
  }

  if (error || !data) {
    return (
      <ErrorBanner
        message={error || "No overview data returned from API."}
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

  const smallBoatSpark = data.small_boats.daily_series
    .slice(-30)
    .map((d) => ({ x: d.date, y: d.daily_arrivals }));

  const backlogSpark = data.asylum_pipeline.quarterly_series.map((q) => ({
    x: q.quarter,
    y: q.backlog_awaiting_decision,
  }));

  const fiscalSpark = data.fiscal.annual_series
    .filter((f) => f.home_office_asylum_spend_gbp_m !== null)
    .map((f) => ({
      x: String(f.year),
      y: f.home_office_asylum_spend_gbp_m ?? 0,
    }));

  const netMigSpark = data.fiscal.annual_series
    .filter((f) => f.net_migration_total !== null)
    .map((f) => ({
      x: String(f.year),
      y: f.net_migration_total ?? 0,
    }));

  const nationalityData = data.demographics.top_nationalities
    .slice(0, 10)
    .map((item) => ({
      name: getBreakdownLabel(item),
      count: item.count,
    }));

  const ageData = data.demographics.age_brackets.map((item) => ({
    name: getBreakdownLabel(item),
    count: item.count,
  }));

  const sexData = data.demographics.sex_breakdown.map((item) => ({
    name: getBreakdownLabel(item),
    count: item.count,
  }));

  const unpublishedList = [
    ...(data.demographics.unpublished_fields ?? []),
    ...(data.fiscal.unpublished_fields ?? []),
  ];

  return (
    <div className="space-y-8">
      <div className="flex flex-col gap-3 border-b border-slate-200 pb-6 dark:border-slate-800 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-blue-700 dark:text-blue-400">
            United Kingdom · National Statistical Briefing
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-50 sm:text-3xl">
            UK Migration, Asylum Support &amp; Local Housing Atlas
          </h1>
          <p className="mt-2 max-w-3xl text-sm leading-relaxed text-slate-600 dark:text-slate-400">
            Population-normalized public records across UK Local Authority
            Districts. Every figure is traced to an official GOV.UK, ONS,
            Police.uk, MHCLG, FCDO, or NHS Digital publication.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <Link
            href="/councils"
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-medium text-white transition hover:bg-blue-700 dark:bg-blue-600 dark:hover:bg-blue-500"
          >
            <span>Explore Councils</span>
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
          <Link
            href="/methodology"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 transition hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
          >
            <span>Sources &amp; Data Gaps</span>
          </Link>
        </div>
      </div>

      {/* KPI Row */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiSparklineCard
          label="Small Boat Arrivals (YTD)"
          value={formatNumber(data.small_boats.ytd_arrivals)}
          subtext={`${formatNumber(
            data.small_boats.ytd_boats
          )} boats · Latest: ${data.small_boats.latest_date ?? "—"}`}
          sparkData={smallBoatSpark}
          color={CHART_PALETTE.navy}
        />
        <KpiSparklineCard
          label="Asylum Backlog"
          value={formatNumber(data.asylum_pipeline.total_backlog)}
          subtext={`Awaiting initial decision (${
            data.asylum_pipeline.latest_quarter ?? "—"
          })`}
          sparkData={backlogSpark}
          color={CHART_PALETTE.teal}
          href="/costs"
        />
        <KpiSparklineCard
          label="Home Office Asylum Spend"
          value={formatCurrencyGBP(data.fiscal.home_office_asylum_spend_gbp_m)}
          subtext={`FY ${data.fiscal.latest_year ?? "—"} · FCDO ODA: ${formatCurrencyGBP(
            data.fiscal.fcdo_oda_in_donor_refugee_gbp_m
          )}`}
          sparkData={fiscalSpark}
          color={CHART_PALETTE.ochre}
          href="/costs"
        />
        <KpiSparklineCard
          label="UK Net Migration"
          value={formatNumber(data.fiscal.net_migration_total)}
          subtext={`ONS latest (${
            data.fiscal.latest_year ?? "—"
          }) · ${formatNumber(data.map_summary.length)} tracked LADs`}
          sparkData={netMigSpark}
          color={CHART_PALETTE.plum}
          href="/councils"
        />
      </div>

      {/* Interactive UK Choropleth Map */}
      <ChartCard
        title="Local Authority Distribution Map"
        subtitle="Toggle between Asylum Support per 1,000 residents, Licensed HMOs per 1,000, and latest 12-month Police recorded crime rate per 1,000 across all UK Local Authority Districts."
        citations={data.citations}
        exportDataset="local_authorities"
        footer="Rates are normalized per 1,000 residents using ONS mid-year population estimates. Click any Local Authority District to inspect its full dossier."
      >
        <UkChoroplethMap councils={data.map_summary} />
      </ChartCard>

      {/* Demographics Breakdowns */}
      <div className="grid gap-6 lg:grid-cols-2">
        <ChartCard
          title="Irregular Arrivals by Nationality"
          subtitle="Top nationalities recorded in Home Office irregular migration statistical tables (Irr_D01)."
          citation={data.demographics.citation}
          exportDataset="irregular_demographics"
        >
          <div className="h-80 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={nationalityData}
                layout="vertical"
                margin={{ top: 4, right: 20, bottom: 4, left: 24 }}
              >
                <CartesianGrid
                  strokeDasharray="3 3"
                  horizontal={false}
                  stroke={chartTheme.gridStroke}
                />
                <XAxis
                  type="number"
                  tick={{ fontSize: 11, fill: chartTheme.axisTick }}
                  tickFormatter={(v: number) => formatNumber(v)}
                />
                <YAxis
                  type="category"
                  dataKey="name"
                  width={105}
                  tick={{ fontSize: 11, fill: chartTheme.axisTickStrong }}
                />
                <Tooltip
                  formatter={(value: number) => [
                    formatNumber(value),
                    "Recorded arrivals",
                  ]}
                  contentStyle={tooltipStyle}
                />
                <Bar
                  dataKey="count"
                  fill={CHART_PALETTE.navy}
                  radius={[0, 4, 4, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>

        <div className="grid gap-6">
          <ChartCard
            title="Age Bracket Distribution"
            subtitle="Recorded age cohorts in Home Office irregular migration tables."
            citation={data.demographics.citation}
            exportDataset="irregular_demographics"
          >
            <div className="h-44 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={ageData}
                  margin={{ top: 4, right: 16, bottom: 4, left: 0 }}
                >
                  <CartesianGrid
                    strokeDasharray="3 3"
                    vertical={false}
                    stroke={chartTheme.gridStroke}
                  />
                  <XAxis
                    dataKey="name"
                    tick={{ fontSize: 11, fill: chartTheme.axisTick }}
                  />
                  <YAxis
                    tick={{ fontSize: 11, fill: chartTheme.axisTick }}
                    tickFormatter={(v: number) => formatNumber(v)}
                  />
                  <Tooltip
                    formatter={(value: number) => [
                      formatNumber(value),
                      "Individuals",
                    ]}
                    contentStyle={tooltipStyle}
                  />
                  <Bar
                    dataKey="count"
                    fill={CHART_PALETTE.teal}
                    radius={[4, 4, 0, 0]}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </ChartCard>

          <ChartCard
            title="Recorded Sex Breakdown"
            subtitle="Home Office irregular arrivals by recorded sex."
            citation={data.demographics.citation}
            exportDataset="irregular_demographics"
          >
            <div className="h-40 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={sexData}
                  layout="vertical"
                  margin={{ top: 4, right: 20, bottom: 4, left: 10 }}
                >
                  <CartesianGrid
                    strokeDasharray="3 3"
                    horizontal={false}
                    stroke={chartTheme.gridStroke}
                  />
                  <XAxis
                    type="number"
                    tick={{ fontSize: 11, fill: chartTheme.axisTick }}
                    tickFormatter={(v: number) => formatNumber(v)}
                  />
                  <YAxis
                    type="category"
                    dataKey="name"
                    width={90}
                    tick={{ fontSize: 11, fill: chartTheme.axisTickStrong }}
                  />
                  <Tooltip
                    formatter={(value: number) => [
                      formatNumber(value),
                      "Individuals",
                    ]}
                    contentStyle={tooltipStyle}
                  />
                  <Bar dataKey="count" radius={[0, 4, 4, 0]}>
                    {sexData.map((_, idx) => (
                      <Cell
                        key={idx}
                        fill={
                          CHART_SERIES_COLORS[idx % CHART_SERIES_COLORS.length]
                        }
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </ChartCard>
        </div>
      </div>

      {/* Annual Taxpayer Cost Breakdown */}
      <ChartCard
        title="Annual Taxpayer Cost: Home Office Asylum Spend vs FCDO ODA"
        subtitle="Home Office Annual Report & Accounts asylum expenditure alongside FCDO Statistics on International Development in-donor refugee costs (£ millions)."
        citations={data.fiscal.citations}
        exportDataset="fiscal_and_context"
        headerRight={
          <Link
            href="/costs"
            className="text-xs font-medium text-blue-700 hover:underline dark:text-blue-400"
          >
            Full fiscal deep dive &rarr;
          </Link>
        }
        footer="Note: FCDO in-donor refugee ODA overlaps partially with Home Office asylum expenditure under OECD-DAC rules and should not be summed naively."
      >
        <div className="h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={data.fiscal.annual_series}
              margin={{ top: 8, right: 20, bottom: 4, left: 4 }}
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
                formatter={(value: number) => [
                  formatCurrencyGBP(value),
                  undefined,
                ]}
                contentStyle={tooltipStyle}
              />
              <Legend
                wrapperStyle={{ fontSize: "12px", color: chartTheme.legendText }}
              />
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

      {/* Unpublished Records Callout */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-[#111827]">
        <div className="flex items-start gap-3">
          <div className="rounded-lg bg-amber-50 p-2 text-amber-800 dark:bg-amber-950/60 dark:text-amber-400">
            <ShieldAlert className="h-5 w-5" aria-hidden="true" />
          </div>
          <div className="flex-1">
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              Official Data Gaps &amp; Unpublished Records
            </h2>
            <p className="mt-1 text-xs leading-relaxed text-slate-600 dark:text-slate-400">
              To maintain strict statistical integrity, this atlas never
              estimates or fabricates metrics that are absent from official UK
              government publications. The following topics are explicitly
              marked as unpublished:
            </p>
            <div className="mt-4 grid gap-3 md:grid-cols-2">
              {unpublishedList.length > 0 ? (
                unpublishedList.map((item, idx) => (
                  <UnpublishedBadge key={idx} metric={item} />
                ))
              ) : (
                <>
                  <UnpublishedBadge
                    label="Religion of Small Boat Arrivals"
                    reason="The Home Office does not collect or publish religious affiliation for irregular arrivals or asylum applicants."
                  />
                  <UnpublishedBadge
                    label="Per-Hotel Commercial Contract Invoices"
                    reason="Individual contingency hotel commercial invoices and nightly room rates are commercially sensitive and not published by the Home Office."
                  />
                </>
              )}
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
