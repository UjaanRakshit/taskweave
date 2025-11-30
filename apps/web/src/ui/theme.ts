// Theme is a data-theme attribute on <html>; tokens.css supplies both palettes.
// We persist the choice in localStorage (this is a Vite SPA, so that is safe and
// SSR is not a concern) and apply it before first paint to avoid a flash.
//
// Storage access goes through window.localStorage when available and falls back
// to an in-memory map, so the theme still works in private mode / storage-
// disabled environments (and in test runners that do not expose a global).

export type Theme = "dark" | "light";

const KEY = "tw-theme";

const memory: Record<string, string> = {};

function store(): Pick<Storage, "getItem" | "setItem"> {
  try {
    if (typeof window !== "undefined" && window.localStorage) return window.localStorage;
  } catch {
    // accessing localStorage can throw in locked-down contexts; fall through
  }
  return {
    getItem: (k: string) => memory[k] ?? null,
    setItem: (k: string, v: string) => {
      memory[k] = v;
    },
  };
}

export function getStoredTheme(): Theme {
  const v = store().getItem(KEY);
  return v === "light" ? "light" : "dark";
}

export function applyTheme(theme: Theme): void {
  document.documentElement.setAttribute("data-theme", theme);
}

export function setTheme(theme: Theme): void {
  try {
    store().setItem(KEY, theme);
  } catch {
    // ignore write failures; the theme still applies for this session
  }
  applyTheme(theme);
}

// Apply the persisted (or default-dark) theme immediately at module load.
export function initTheme(): Theme {
  const theme = getStoredTheme();
  applyTheme(theme);
  return theme;
}
