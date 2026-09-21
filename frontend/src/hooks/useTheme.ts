import { useCallback, useEffect, useSyncExternalStore } from "react";

export type ThemePreference = "light" | "dark" | "system";
type ResolvedTheme = "light" | "dark";

const STORAGE_KEY = "open-aeo.theme";
const listeners = new Set<() => void>();
const media = window.matchMedia("(prefers-color-scheme: dark)");

function getPreference(): ThemePreference {
  const stored = localStorage.getItem(STORAGE_KEY);
  return stored === "light" || stored === "dark" ? stored : "system";
}

function resolve(pref: ThemePreference): ResolvedTheme {
  return pref === "system" ? (media.matches ? "dark" : "light") : pref;
}

function applyToDocument(pref: ThemePreference): void {
  document.documentElement.dataset.theme = resolve(pref);
}

// Apply immediately at module load (not just on first render) so there's no flash
// of the wrong theme before React mounts.
applyToDocument(getPreference());

function setPreference(pref: ThemePreference): void {
  localStorage.setItem(STORAGE_KEY, pref);
  applyToDocument(pref);
  listeners.forEach((l) => l());
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

// Keep "system" live if the OS theme changes while the tab is open.
media.addEventListener("change", () => {
  if (getPreference() === "system") {
    applyToDocument("system");
    listeners.forEach((l) => l());
  }
});

/** Light/dark/system theme preference, applied as `data-theme` on <html> (see
 * index.css / chartTokens.css for the token overrides that key off it). Persisted
 * to localStorage; "system" tracks prefers-color-scheme live. */
export function useTheme() {
  const preference = useSyncExternalStore(subscribe, getPreference);

  useEffect(() => {
    applyToDocument(preference);
  }, [preference]);

  const setTheme = useCallback((pref: ThemePreference) => setPreference(pref), []);

  return { preference, resolved: resolve(preference), setTheme };
}
