"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  BarChart3,
  Building2,
  GitCompareArrows,
  Globe2,
  MapPin,
  Menu,
  Moon,
  PoundSterling,
  Scale,
  Search,
  Sun,
  TrendingUp,
  X,
} from "lucide-react";
import { searchCouncils } from "@/lib/api";
import type { CouncilSearchItem } from "@/lib/types";
import { cn, formatNumber } from "@/lib/utils";
import { useTheme } from "@/components/ThemeProvider";

const NAV_LINKS = [
  { href: "/", label: "National Overview", icon: Globe2 },
  { href: "/councils", label: "Council Explorer", icon: Building2 },
  { href: "/compare", label: "Compare Areas", icon: GitCompareArrows },
  { href: "/timelines", label: "Crime & Housing Timelines", icon: TrendingUp },
  { href: "/costs", label: "Costs & Asylum Pipeline", icon: PoundSterling },
  { href: "/methodology", label: "Methodology & Data Gaps", icon: Scale },
];

export function Navbar() {
  const pathname = usePathname();
  const router = useRouter();
  const { isDark, toggleTheme } = useTheme();

  const [mobileOpen, setMobileOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<CouncilSearchItem[]>([]);
  const [matchType, setMatchType] = useState<string>("");
  const [loading, setLoading] = useState(false);
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);

  const searchBoxRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleOutsideClick = (e: MouseEvent) => {
      if (
        searchBoxRef.current &&
        !searchBoxRef.current.contains(e.target as Node)
      ) {
        setDropdownOpen(false);
      }
    };
    document.addEventListener("mousedown", handleOutsideClick);
    return () => document.removeEventListener("mousedown", handleOutsideClick);
  }, []);

  useEffect(() => {
    const trimmed = query.trim();
    if (!trimmed) {
      setResults([]);
      setMatchType("");
      setLoading(false);
      return;
    }

    const controller = new AbortController();
    const timer = setTimeout(async () => {
      setLoading(true);
      try {
        const res = await searchCouncils(trimmed, controller.signal);
        setResults(res.results.slice(0, 8));
        setMatchType(res.match_type);
        setActiveIndex(-1);
      } catch (err) {
        if (!(err instanceof DOMException && err.name === "AbortError")) {
          setResults([]);
        }
      } finally {
        setLoading(false);
      }
    }, 200);

    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [query]);

  const navigateToCouncil = (ladCode: string) => {
    setDropdownOpen(false);
    setQuery("");
    setMobileOpen(false);
    router.push(`/council/${encodeURIComponent(ladCode)}`);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (!dropdownOpen || results.length === 0) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActiveIndex((prev) => (prev + 1) % results.length);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActiveIndex((prev) => (prev <= 0 ? results.length - 1 : prev - 1));
    } else if (e.key === "Enter") {
      e.preventDefault();
      const target = results[activeIndex >= 0 ? activeIndex : 0];
      if (target) {
        navigateToCouncil(target.lad_code);
      }
    } else if (e.key === "Escape") {
      setDropdownOpen(false);
    }
  };

  return (
    <header className="sticky top-0 z-40 border-b border-slate-200 bg-white/95 backdrop-blur dark:border-slate-800 dark:bg-[#111827]/95">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="flex h-16 items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <Link href="/" className="flex items-center gap-2.5 group">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-slate-900 text-white shadow-sm transition group-hover:bg-blue-700 dark:bg-blue-600 dark:group-hover:bg-blue-500">
                <BarChart3 className="h-5 w-5" aria-hidden="true" />
              </div>
              <div className="min-w-0">
                <span className="block truncate text-sm font-bold tracking-tight text-slate-900 dark:text-slate-50 sm:text-base">
                  UK Migration &amp; Housing Atlas
                </span>
                <span className="hidden text-[11px] font-medium text-slate-500 dark:text-slate-400 sm:block">
                  Official GOV.UK, ONS, Police &amp; NHS Statistics
                </span>
              </div>
            </Link>
          </div>

          <div className="flex items-center gap-2.5 min-w-0 flex-1 justify-end">
            <div
              ref={searchBoxRef}
              className="relative flex-1 min-w-0 max-w-xs sm:max-w-sm lg:max-w-[340px] box-border"
            >
              <label htmlFor="global-council-search" className="sr-only">
                Search UK council or postcode
              </label>
              <div className="relative">
                <Search
                  className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400 dark:text-slate-500"
                  aria-hidden="true"
                />
                <input
                  id="global-council-search"
                  type="search"
                  value={query}
                  onFocus={() => {
                    if (query.trim().length > 0) setDropdownOpen(true);
                  }}
                  onChange={(e) => {
                    setQuery(e.target.value);
                    setDropdownOpen(true);
                  }}
                  onKeyDown={handleKeyDown}
                  placeholder="Search council or postcode (e.g. SW1A 1AA)..."
                  autoComplete="off"
                  className="box-border w-full rounded-lg border border-slate-300 bg-slate-50 py-2 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 transition focus:border-blue-600 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-600/15 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100 dark:placeholder:text-slate-500 dark:focus:border-blue-500 dark:focus:bg-slate-950"
                />
              </div>

              {dropdownOpen && query.trim().length > 0 && (
                <div
                  role="listbox"
                  className="absolute left-0 right-0 mt-1.5 overflow-hidden rounded-lg border border-slate-200 bg-white shadow-xl dark:border-slate-700 dark:bg-[#111827]"
                >
                  {loading ? (
                    <div className="px-4 py-3 text-xs text-slate-500 dark:text-slate-400">
                      Searching local authorities &amp; postcodes...
                    </div>
                  ) : results.length === 0 ? (
                    <div className="px-4 py-3 text-xs text-slate-500 dark:text-slate-400">
                      No matching council or UK postcode found for &ldquo;
                      {query.trim()}&rdquo;.
                    </div>
                  ) : (
                    <ul className="divide-y divide-slate-100 dark:divide-slate-800 max-h-80 overflow-y-auto">
                      {results.map((item, idx) => (
                        <li key={item.lad_code}>
                          <button
                            type="button"
                            onClick={() => navigateToCouncil(item.lad_code)}
                            className={cn(
                              "flex w-full items-center justify-between gap-3 px-3.5 py-2.5 text-left transition",
                              idx === activeIndex
                                ? "bg-blue-50 dark:bg-blue-950/60"
                                : "hover:bg-slate-50 dark:hover:bg-slate-800/70"
                            )}
                          >
                            <div className="min-w-0">
                              <div className="flex items-center gap-1.5">
                                <MapPin
                                  className="h-3.5 w-3.5 shrink-0 text-blue-700 dark:text-blue-400"
                                  aria-hidden="true"
                                />
                                <span className="truncate text-sm font-medium text-slate-900 dark:text-slate-100">
                                  {item.lad_name}
                                </span>
                              </div>
                              <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                                {item.region} · {item.nation} ·{" "}
                                <span className="font-mono text-[11px]">
                                  {item.lad_code}
                                </span>
                                {item.matched_postcode && (
                                  <span className="ml-1.5 rounded bg-blue-100 px-1.5 py-0.5 font-mono text-[10px] font-medium text-blue-800 dark:bg-blue-900/60 dark:text-blue-200">
                                    {item.matched_postcode}
                                  </span>
                                )}
                              </p>
                            </div>
                            <span className="shrink-0 text-xs text-slate-500 dark:text-slate-400 tabular-nums">
                              Pop. {formatNumber(item.population)}
                            </span>
                          </button>
                        </li>
                      ))}
                      {matchType && (
                        <li className="bg-slate-50 px-3.5 py-1.5 text-[11px] text-slate-500 dark:bg-slate-900/70 dark:text-slate-400">
                          Matched via{" "}
                          <span className="font-medium text-slate-700 dark:text-slate-200">
                            {matchType.replace(/_/g, " ")}
                          </span>
                        </li>
                      )}
                    </ul>
                  )}
                </div>
              )}
            </div>

            <button
              type="button"
              data-testid="theme-toggle"
              onClick={toggleTheme}
              aria-label="Toggle color theme"
              title={isDark ? "Switch to Light Mode" : "Switch to Dark Mode"}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-slate-300 bg-slate-50 px-2.5 py-2 text-xs font-medium text-slate-700 transition hover:bg-slate-100 hover:text-slate-900 dark:border-slate-700 dark:bg-slate-800/80 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              {isDark ? (
                <>
                  <Sun className="h-4 w-4 text-amber-400" aria-hidden="true" />
                  <span className="hidden sm:inline">Light</span>
                </>
              ) : (
                <>
                  <Moon className="h-4 w-4 text-slate-600" aria-hidden="true" />
                  <span className="hidden sm:inline">Dark</span>
                </>
              )}
            </button>

            <button
              type="button"
              onClick={() => setMobileOpen((prev) => !prev)}
              className="inline-flex shrink-0 items-center justify-center rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-50 hover:text-slate-900 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800 lg:hidden"
              aria-label="Toggle navigation menu"
              aria-expanded={mobileOpen}
            >
              {mobileOpen ? (
                <X className="h-5 w-5" />
              ) : (
                <Menu className="h-5 w-5" />
              )}
            </button>
          </div>
        </div>

        <nav
          aria-label="Primary navigation"
          className="hidden border-t border-slate-100 dark:border-slate-800 lg:flex lg:items-center lg:gap-1 lg:py-1.5"
        >
          {NAV_LINKS.map((item) => {
            const Icon = item.icon;
            const active =
              item.href === "/"
                ? pathname === "/"
                : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition",
                  active
                    ? "bg-slate-900 text-white dark:bg-blue-600 dark:text-white"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-white"
                )}
              >
                <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>
      </div>

      {mobileOpen && (
        <nav
          aria-label="Mobile navigation"
          className="border-t border-slate-200 bg-white px-4 py-3 dark:border-slate-800 dark:bg-[#111827] lg:hidden"
        >
          <ul className="space-y-1">
            {NAV_LINKS.map((item) => {
              const Icon = item.icon;
              const active =
                item.href === "/"
                  ? pathname === "/"
                  : pathname.startsWith(item.href);
              return (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    onClick={() => setMobileOpen(false)}
                    className={cn(
                      "flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium",
                      active
                        ? "bg-slate-900 text-white dark:bg-blue-600 dark:text-white"
                        : "text-slate-700 hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800"
                    )}
                  >
                    <Icon className="h-4 w-4" aria-hidden="true" />
                    <span>{item.label}</span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>
      )}
    </header>
  );
}
