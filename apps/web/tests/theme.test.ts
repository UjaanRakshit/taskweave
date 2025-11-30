// Toggling the theme sets data-theme on <html> and persists across reloads.

import { beforeEach, describe, expect, it } from "vitest";

import { applyTheme, getStoredTheme, initTheme, setTheme } from "@/ui/theme";

describe("theme", () => {
  beforeEach(() => {
    window.localStorage?.clear();
    document.documentElement.removeAttribute("data-theme");
  });

  it("defaults to dark when nothing is stored", () => {
    expect(getStoredTheme()).toBe("dark");
    expect(initTheme()).toBe("dark");
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
  });

  it("setTheme applies the attribute and persists the choice", () => {
    setTheme("light");
    expect(document.documentElement.getAttribute("data-theme")).toBe("light");
    // a fresh read (simulating reload) returns the persisted value
    expect(getStoredTheme()).toBe("light");
  });

  it("applyTheme reflects the persisted value on reload", () => {
    setTheme("light");
    document.documentElement.removeAttribute("data-theme");
    initTheme();
    expect(document.documentElement.getAttribute("data-theme")).toBe("light");
  });

  it("toggling back to dark persists", () => {
    setTheme("light");
    setTheme("dark");
    expect(getStoredTheme()).toBe("dark");
    applyTheme(getStoredTheme());
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
  });
});
