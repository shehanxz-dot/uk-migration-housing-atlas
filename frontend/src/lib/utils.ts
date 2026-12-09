import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

export function formatNumber(
  value: number | null | undefined,
  decimals = 0
): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  return new Intl.NumberFormat("en-GB", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(value);
}

export function formatCompact(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  return new Intl.NumberFormat("en-GB", {
    notation: "compact",
    maximumFractionDigits: 1,
  }).format(value);
}

export function formatCurrencyGBP(
  millions: number | null | undefined
): string {
  if (millions === null || millions === undefined || Number.isNaN(millions)) {
    return "—";
  }
  if (Math.abs(millions) >= 1000) {
    return `£${(millions / 1000).toFixed(2)}bn`;
  }
  return `£${formatNumber(millions, 0)}m`;
}

export function formatPercent(
  value: number | null | undefined,
  decimals = 1
): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  return `${value.toFixed(decimals)}%`;
}

export function formatSignedDelta(
  value: number | null | undefined,
  decimals = 2,
  suffix = ""
): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  const sign = value > 0 ? "+" : "";
  return `${sign}${value.toFixed(decimals)}${suffix}`;
}

export const CHART_PALETTE = {
  navy: "#1d4ed8",
  teal: "#0f766e",
  ochre: "#b45309",
  slate: "#64748b",
  plum: "#6d28d9",
  navyLight: "#93c5fd",
  tealLight: "#5eead4",
  ochreLight: "#fcd34d",
  slateLight: "#cbd5e1",
  plumLight: "#c4b5fd",
} as const;

export const CHART_SERIES_COLORS = [
  CHART_PALETTE.navy,
  CHART_PALETTE.teal,
  CHART_PALETTE.ochre,
  CHART_PALETTE.plum,
  CHART_PALETTE.slate,
] as const;
