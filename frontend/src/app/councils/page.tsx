"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  ArrowUpDown,
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  MapPin,
  Search,
} from "lucide-react";
import { getCouncilsPage, searchCouncils } from "@/lib/api";
import type {
  CouncilSearchItem,
  CouncilsPageResponse,
} from "@/lib/types";
import { formatNumber } from "@/lib/utils";
import { ChartCard } from "@/components/ChartCard";
import { ErrorBanner, PageLoadingSkeleton } from "@/components/StatusStates";

type SortKey =
  | "lad_name"
  | "population"
  | "asylum_support_per_1000"
  | "contingency_hotel_count"
  | "dispersed_count"
  | "hmo_per_1000"
  | "crime_rate_per_1000_latest_12m";

const PAGE_SIZE = 50;

export default function CouncilExplorerPage() {
  const [pageData, setPageData] = useState<CouncilsPageResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [filterText, setFilterText] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [nationFilter, setNationFilter] = useState("ALL");
  const [regionFilter, setRegionFilter] = useState("ALL");
  const [sortKey, setSortKey] = useState<SortKey>("asylum_support_per_1000");
  const [sortDesc, setSortDesc] = useState(true);
  const [offset, setOffset] = useState(0);

  const [postcodeMatches, setPostcodeMatches] = useState<CouncilSearchItem[]>(
    []
  );
  const [apiMatchType, setApiMatchType] = useState("");

  // Debounce search text
  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedQuery(filterText.trim());
      setOffset(0);
    }, 200);
    return () => clearTimeout(timer);
  }, [filterText]);

  // Fetch paginated councils from /api/v1/councils
  const loadPage = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await getCouncilsPage({
        limit: PAGE_SIZE,
        offset,
        nation: nationFilter !== "ALL" ? nationFilter : undefined,
        region: regionFilter !== "ALL" ? regionFilter : undefined,
        q: debouncedQuery || undefined,
        sort_by: sortKey,
        sort_dir: sortDesc ? "desc" : "asc",
      });
      setPageData(res);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load council directory."
      );
    } finally {
      setLoading(false);
    }
  }, [offset, nationFilter, regionFilter, debouncedQuery, sortKey, sortDesc]);

  useEffect(() => {
    loadPage();
  }, [loadPage]);

  // Also check /api/v1/councils/search when query >= 2 chars to surface explicit postcode badge
  useEffect(() => {
    if (debouncedQuery.length < 2) {
      setPostcodeMatches([]);
      setApiMatchType("");
      return;
    }
    const controller = new AbortController();
    searchCouncils(debouncedQuery, controller.signal)
      .then((res) => {
        setPostcodeMatches(res.results);
        setApiMatchType(res.match_type);
      })
      .catch(() => {
        setPostcodeMatches([]);
        setApiMatchType("");
      });
    return () => controller.abort();
  }, [debouncedQuery]);

  const postcodeBadgeMatch = useMemo(() => {
    if (!apiMatchType.includes("postcode") || postcodeMatches.length === 0) {
      return null;
    }
    const first = postcodeMatches[0];
    return {
      postcode: first.matched_postcode || debouncedQuery.toUpperCase(),
      ladName: first.lad_name,
      ladCode: first.lad_code,
    };
  }, [apiMatchType, postcodeMatches, debouncedQuery]);

  const handleSort = (key: SortKey) => {
    setOffset(0);
    if (sortKey === key) {
      setSortDesc((prev) => !prev);
    } else {
      setSortKey(key);
      setSortDesc(key !== "lad_name");
    }
  };

  if (loading && !pageData) {
    return <PageLoadingSkeleton title="Loading UK council directory..." />;
  }

  if (error && !pageData) {
    return (
      <ErrorBanner
        message={error || "Unable to load council directory."}
        onRetry={loadPage}
      />
    );
  }

  const items = pageData?.items ?? [];
  const total = pageData?.total ?? 0;
  const nations = pageData?.nations ?? [];
  const regions = pageData?.regions ?? [];
  const currentPage = Math.floor(offset / PAGE_SIZE) + 1;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div className="space-y-6">
      <div className="border-b border-slate-200 pb-5 dark:border-slate-800">
        <p className="text-xs font-semibold uppercase tracking-wider text-blue-700 dark:text-blue-400">
          Nationwide Local Authority Directory
        </p>
        <h1 className="mt-1 text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-50">
          UK Council Explorer
        </h1>
        <p className="mt-1.5 max-w-3xl text-sm text-slate-600 dark:text-slate-400">
          Browse and filter all UK Local Authority Districts across England,
          Scotland, Wales, and Northern Ireland with population-normalized
          asylum support, licensed HMO density, and recorded crime rates.
        </p>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadPage} />}

      <ChartCard
        title={`Tracked Local Authorities (${formatNumber(total)})`}
        subtitle="Filter by UK postcode, council name, nation, or region. Click any column heading to sort."
        citations={pageData?.citations ?? []}
        exportDataset="local_authorities"
      >
        <div className="mb-4 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="relative flex-1 max-w-md">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400 dark:text-slate-500"
              aria-hidden="true"
            />
            <input
              id="council-directory-filter"
              type="search"
              value={filterText}
              onChange={(e) => setFilterText(e.target.value)}
              placeholder="Filter by council, region, LAD code, or UK postcode (e.g. CT16 1AA, EH1 1YZ)..."
              className="w-full rounded-lg border border-slate-300 bg-slate-50 py-2 pl-9 pr-3 text-sm text-slate-900 focus:border-blue-600 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100 dark:placeholder:text-slate-500 dark:focus:border-blue-500"
            />
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="flex flex-wrap items-center gap-1.5">
              {["ALL", ...nations].map((nation) => (
                <button
                  key={nation}
                  type="button"
                  onClick={() => {
                    setNationFilter(nation);
                    setRegionFilter("ALL");
                    setOffset(0);
                  }}
                  className={`rounded-md border px-2.5 py-1 text-xs font-medium transition ${
                    nationFilter === nation
                      ? "border-slate-900 bg-slate-900 text-white dark:border-blue-500 dark:bg-blue-600 dark:text-white"
                      : "border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
                  }`}
                >
                  {nation === "ALL" ? "All UK" : nation}
                </button>
              ))}
            </div>

            {regions.length > 0 && (
              <select
                aria-label="Filter by region"
                value={regionFilter}
                onChange={(e) => {
                  setRegionFilter(e.target.value);
                  setOffset(0);
                }}
                className="rounded-md border border-slate-300 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-800 focus:border-blue-600 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
              >
                <option value="ALL">All regions</option>
                {regions.map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            )}
          </div>
        </div>

        {(postcodeBadgeMatch || loading) && (
          <div className="mb-3 flex flex-wrap items-center gap-2 text-xs">
            {postcodeBadgeMatch && (
              <span
                data-testid="postcode-match-badge"
                className="inline-flex items-center gap-1.5 rounded-md border border-blue-200 bg-blue-50 px-2.5 py-1 font-medium text-blue-900 dark:border-blue-500/30 dark:bg-blue-950/60 dark:text-blue-200"
              >
                <MapPin
                  className="h-3.5 w-3.5 text-blue-700 dark:text-blue-400"
                  aria-hidden="true"
                />
                <span>
                  Postcode{" "}
                  <span className="font-mono font-semibold">
                    {postcodeBadgeMatch.postcode}
                  </span>{" "}
                  &rarr; {postcodeBadgeMatch.ladName} (
                  <span className="font-mono">{postcodeBadgeMatch.ladCode}</span>)
                </span>
              </span>
            )}
            {loading && (
              <span className="text-slate-500 dark:text-slate-400">
                Updating directory...
              </span>
            )}
          </div>
        )}

        <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800">
          <table className="min-w-full divide-y divide-slate-200 text-sm dark:divide-slate-800">
            <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-600 dark:bg-slate-900/80 dark:text-slate-400">
              <tr>
                <th className="px-4 py-3 text-left">
                  <button
                    type="button"
                    onClick={() => handleSort("lad_name")}
                    className="inline-flex items-center gap-1 hover:text-slate-900 dark:hover:text-slate-100"
                  >
                    Council <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-4 py-3 text-right">
                  <button
                    type="button"
                    onClick={() => handleSort("population")}
                    className="inline-flex items-center gap-1 hover:text-slate-900 dark:hover:text-slate-100"
                  >
                    Population <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-4 py-3 text-right">
                  <button
                    type="button"
                    onClick={() => handleSort("asylum_support_per_1000")}
                    className="inline-flex items-center gap-1 hover:text-slate-900 dark:hover:text-slate-100"
                  >
                    Asylum / 1k <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-4 py-3 text-right">
                  <button
                    type="button"
                    onClick={() => handleSort("contingency_hotel_count")}
                    className="inline-flex items-center gap-1 hover:text-slate-900 dark:hover:text-slate-100"
                  >
                    Hotels <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-4 py-3 text-right">
                  <button
                    type="button"
                    onClick={() => handleSort("dispersed_count")}
                    className="inline-flex items-center gap-1 hover:text-slate-900 dark:hover:text-slate-100"
                  >
                    Dispersed <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-4 py-3 text-right">
                  <button
                    type="button"
                    onClick={() => handleSort("hmo_per_1000")}
                    className="inline-flex items-center gap-1 hover:text-slate-900 dark:hover:text-slate-100"
                  >
                    HMOs / 1k <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-4 py-3 text-right">
                  <button
                    type="button"
                    onClick={() => handleSort("crime_rate_per_1000_latest_12m")}
                    className="inline-flex items-center gap-1 hover:text-slate-900 dark:hover:text-slate-100"
                  >
                    Crime / 1k <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-4 py-3 text-right">Dossier</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 bg-white dark:divide-slate-800/80 dark:bg-[#111827]">
              {items.map((c) => (
                <tr
                  key={c.lad_code}
                  className="hover:bg-slate-50/80 dark:hover:bg-slate-800/50"
                >
                  <td className="px-4 py-3">
                    <Link
                      href={`/council/${encodeURIComponent(c.lad_code)}`}
                      className="font-semibold text-slate-900 hover:text-blue-700 dark:text-slate-100 dark:hover:text-blue-400"
                    >
                      {c.lad_name}
                    </Link>
                    <div className="text-xs text-slate-500 dark:text-slate-400">
                      {c.region} · {c.nation} ·{" "}
                      <span className="font-mono">{c.lad_code}</span>
                    </div>
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums text-slate-700 dark:text-slate-300">
                    {formatNumber(c.population)}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums font-semibold text-blue-700 dark:text-blue-400">
                    {c.asylum_support_per_1000.toFixed(2)}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums text-slate-700 dark:text-slate-300">
                    {formatNumber(c.contingency_hotel_count)}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums text-slate-700 dark:text-slate-300">
                    {formatNumber(c.dispersed_count)}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums font-medium text-teal-700 dark:text-teal-400">
                    {c.hmo_per_1000.toFixed(2)}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums font-medium text-amber-800 dark:text-amber-400">
                    {c.crime_rate_per_1000_latest_12m !== null
                      ? c.crime_rate_per_1000_latest_12m.toFixed(1)
                      : "—"}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <Link
                      href={`/council/${encodeURIComponent(c.lad_code)}`}
                      className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:border-blue-300 hover:bg-blue-50 hover:text-blue-700 dark:border-slate-700 dark:text-slate-200 dark:hover:border-blue-500 dark:hover:bg-blue-950/60 dark:hover:text-blue-300"
                    >
                      <span>Open</span>
                      <ExternalLink className="h-3 w-3" aria-hidden="true" />
                    </Link>
                  </td>
                </tr>
              ))}
              {items.length === 0 && (
                <tr>
                  <td
                    colSpan={8}
                    className="px-4 py-8 text-center text-sm text-slate-500 dark:text-slate-400"
                  >
                    No local authorities match your filter criteria.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination Controls */}
        <div className="mt-4 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between text-xs text-slate-600 dark:text-slate-400">
          <span className="tabular-nums">
            Showing {total === 0 ? 0 : offset + 1}–
            {Math.min(offset + PAGE_SIZE, total)} of {formatNumber(total)}{" "}
            councils (Page {currentPage} of {totalPages})
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={offset === 0}
              onClick={() => setOffset((prev) => Math.max(0, prev - PAGE_SIZE))}
              className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-3 py-1.5 font-medium text-slate-700 transition hover:bg-slate-50 disabled:opacity-40 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Previous</span>
            </button>
            <button
              type="button"
              disabled={offset + PAGE_SIZE >= total}
              onClick={() => setOffset((prev) => prev + PAGE_SIZE)}
              className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-3 py-1.5 font-medium text-slate-700 transition hover:bg-slate-50 disabled:opacity-40 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              <span>Next</span>
              <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>
        </div>
      </ChartCard>
    </div>
  );
}
