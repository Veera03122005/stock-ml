import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { Capacitor } from "@capacitor/core";
import { StatusBar, Style } from "@capacitor/status-bar";

export type ThemeMode = "light" | "dark" | "system";
export type ResolvedTheme = "light" | "dark";

const KEY_THEME = "smartstock_theme";

function readStoredMode(): ThemeMode {
  try {
    const raw = localStorage.getItem(KEY_THEME);
    if (raw === "light" || raw === "dark" || raw === "system") return raw;
  } catch {
    // ignore storage access errors
  }
  return "system";
}

function getSystemDark(): boolean {
  try {
    return Boolean(window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches);
  } catch {
    return false;
  }
}

export interface ThemePalette {
  bg: string;
  card: string;
  line: string;
  text: string;
  muted: string;
  brand: string;
  brandSoft: string;
  ok: string;
  warn: string;
  bad: string;
  info: string;
}

function readPaletteFromCss(): ThemePalette {
  const cs = getComputedStyle(document.documentElement);
  const v = (name: string) => cs.getPropertyValue(name).trim();
  return {
    bg: v("--bg"),
    card: v("--card"),
    line: v("--line"),
    text: v("--text"),
    muted: v("--muted"),
    brand: v("--brand"),
    brandSoft: v("--brand-soft"),
    ok: v("--ok"),
    warn: v("--warn"),
    bad: v("--bad"),
    info: v("--info"),
  };
}

interface ThemeContextValue {
  mode: ThemeMode;
  resolvedTheme: ResolvedTheme;
  palette: ThemePalette;
  setThemeMode: (next: ThemeMode) => void;
  toggleTheme: () => void;
}

const ThemeContext = createContext<ThemeContextValue | null>(null);

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  const [mode, setMode] = useState<ThemeMode>(readStoredMode);
  const [systemDark, setSystemDark] = useState<boolean>(getSystemDark);
  const resolvedTheme: ResolvedTheme = mode === "system" ? (systemDark ? "dark" : "light") : mode;
  const [palette, setPalette] = useState<ThemePalette>(() => {
    if (typeof document === "undefined") {
      return {
        bg: "",
        card: "",
        line: "",
        text: "",
        muted: "",
        brand: "",
        brandSoft: "",
        ok: "",
        warn: "",
        bad: "",
        info: "",
      };
    }
    return readPaletteFromCss();
  });

  useEffect(() => {
    if (!window.matchMedia) return;
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const onChange = (e: MediaQueryListEvent) => setSystemDark(e.matches);
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);

  useEffect(() => {
    const isDark = resolvedTheme === "dark";
    document.documentElement.classList.toggle("dark", isDark);
    document.documentElement.style.colorScheme = isDark ? "dark" : "light";

    const nextPalette = readPaletteFromCss();
    setPalette(nextPalette);

    if (Capacitor.isNativePlatform()) {
      const bg = nextPalette.bg;
      if (bg) {
        void StatusBar.setBackgroundColor({ color: bg }).catch(() => {});
      }
      void StatusBar.setStyle({ style: isDark ? Style.Dark : Style.Light }).catch(() => {});
    }
  }, [resolvedTheme]);

  const setThemeMode = useCallback((next: ThemeMode) => {
    setMode(next);
    try {
      localStorage.setItem(KEY_THEME, next);
    } catch {
      // ignore storage access errors
    }
  }, []);

  const toggleTheme = useCallback(() => {
    setThemeMode(resolvedTheme === "dark" ? "light" : "dark");
  }, [resolvedTheme, setThemeMode]);

  return (
    <ThemeContext.Provider value={{ mode, resolvedTheme, palette, setThemeMode, toggleTheme }}>
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme(): ThemeContextValue {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error("useTheme must be used inside ThemeProvider");
  return ctx;
}
