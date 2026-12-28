// How a reader likes to read (size, width, font, spacing, contrast), remembered in this
// browser only (theme.ts's guarded storage), applied as attributes on <html>
// that index.css turns into sizes, so nothing re-renders to apply them.
import { useSyncExternalStore } from "react";
import { readStored, writeStored } from "@/lib/theme";

export type ReaderSize = "s" | "m" | "l";
export type ReaderWidth = "full" | "narrow";
export type ReaderFont = "sans" | "serif";
export interface ReaderPrefs {
  size: ReaderSize;
  width: ReaderWidth;
  font: ReaderFont;
  /** More room between letters, words and lines (WCAG 1.4.12's values). */
  airy: boolean;
  /** Stronger text, borders and links. */
  contrast: boolean;
  /** Long code lines wrap instead of scrolling sideways. */
  wrap: boolean;
}

const KEY = "docuwaves-reader";
const listeners = new Set<() => void>();

function prefersContrast(): boolean {
  return typeof window.matchMedia === "function" && window.matchMedia("(prefers-contrast: more)").matches;
}

function load(): ReaderPrefs {
  try {
    const raw = JSON.parse(readStored(KEY) ?? "{}") as Partial<ReaderPrefs>;
    return {
      size: raw.size === "s" || raw.size === "l" ? raw.size : "m",
      width: raw.width === "narrow" ? "narrow" : "full",
      font: raw.font === "serif" ? "serif" : "sans",
      airy: raw.airy === true,
      // Somebody who asked their system for more contrast has asked.
      contrast: raw.contrast ?? prefersContrast(),
      wrap: raw.wrap === true,
    };
  } catch {
    return { size: "m", width: "full", font: "sans", airy: false, contrast: false, wrap: false };
  }
}

let current = load();

export function applyReaderPrefs(prefs: ReaderPrefs = current): void {
  const root = document.documentElement;
  root.dataset.readerSize = prefs.size;
  root.dataset.readerWidth = prefs.width;
  root.dataset.readerFont = prefs.font;
  root.toggleAttribute("data-reader-airy", prefs.airy);
  root.toggleAttribute("data-reader-contrast", prefs.contrast);
  root.toggleAttribute("data-reader-wrap", prefs.wrap);
}

export function setReaderPrefs(next: Partial<ReaderPrefs>): void {
  current = { ...current, ...next };
  writeStored(KEY, JSON.stringify(current));
  applyReaderPrefs(current);
  listeners.forEach((listener) => listener());
}

export function useReaderPrefs(): ReaderPrefs {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => current,
  );
}
