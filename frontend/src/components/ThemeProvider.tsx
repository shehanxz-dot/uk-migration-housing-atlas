"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

export type AtlasTheme = "dark" | "light";

const STORAGE_KEY = "atlas-theme";

export interface ChartThemeTokens {
  gridStroke: string;
  axisTick: string;
  axisTickStrong: string;
  tooltipBg: string;
  tooltipBorder: string;
  tooltipText: string;
  legendText: string;
}

interface ThemeContextValue {
  theme: AtlasTheme;
  isDark: boolean;
  setTheme: (next: AtlasTheme) => void;
  toggleTheme: () => void;
  chartTheme: ChartThemeTokens;
}

const DARK_CHART_TOKENS: ChartThemeTokens = {
  gridStroke: "#1e293b",
  axisTick: "#94a3b8",
  axisTickStrong: "#e2e8f0",
  tooltipBg: "#0f172a",
  tooltipBorder: "#334155",
  tooltipText: "#f8fafc",
  legendText: "#cbd5e1",
};

const LIGHT_CHART_TOKENS: ChartThemeTokens = {
  gridStroke: "#e2e8f0",
  axisTick: "#475569",
  axisTickStrong: "#0f172a",
  tooltipBg: "#ffffff",
  tooltipBorder: "#cbd5e1",
  tooltipText: "#0f172a",
  legendText: "#334155",
};

const ThemeContext = createContext<ThemeContextValue>({
  theme: "dark",
  isDark: true,
  setTheme: () => {},
  toggleTheme: () => {},
  chartTheme: DARK_CHART_TOKENS,
});

function applyDomTheme(next: AtlasTheme) {
  if (typeof document === "undefined") return;
  const root = document.documentElement;
  if (next === "dark") {
    root.classList.add("dark");
  } else {
    root.classList.remove("dark");
  }
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<AtlasTheme>("dark");

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem(STORAGE_KEY);
      if (saved === "light" || saved === "dark") {
        setThemeState(saved);
        applyDomTheme(saved);
      } else {
        setThemeState("dark");
        applyDomTheme("dark");
      }
    } catch {
      applyDomTheme("dark");
    }
  }, []);

  const setTheme = useCallback((next: AtlasTheme) => {
    setThemeState(next);
    applyDomTheme(next);
    try {
      window.localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // ignore storage errors in private browsing
    }
  }, []);

  const toggleTheme = useCallback(() => {
    setThemeState((prev) => {
      const next: AtlasTheme = prev === "dark" ? "light" : "dark";
      applyDomTheme(next);
      try {
        window.localStorage.setItem(STORAGE_KEY, next);
      } catch {
        // ignore storage errors
      }
      return next;
    });
  }, []);

  const value = useMemo<ThemeContextValue>(
    () => ({
      theme,
      isDark: theme === "dark",
      setTheme,
      toggleTheme,
      chartTheme: theme === "dark" ? DARK_CHART_TOKENS : LIGHT_CHART_TOKENS,
    }),
    [theme, setTheme, toggleTheme]
  );

  return (
    <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>
  );
}

export function useTheme(): ThemeContextValue {
  return useContext(ThemeContext);
}
