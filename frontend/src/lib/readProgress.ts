/**
 * Which pages a reader has ticked off, and how far they got in long ones.
 * Kept in this browser only, like bookmarks (lib/readerHistory.ts).
 */
import { useSyncExternalStore } from "react";
import { readStored, writeStored } from "@/lib/theme";

const DONE_KEY = "docuwaves-done";
const PLACES_KEY = "docuwaves-places";
const MAX_DONE = 1000;
const MAX_PLACES = 60;

export type Place = {
  /** Share of the page above the window, 0 to 1. */
  ratio: number;
  /** The section being read: found again even when the page has grown. */
  id: string;
  title: string;
};

function loadDone(): Set<string> {
  try {
    const raw: unknown = JSON.parse(readStored(DONE_KEY) ?? "[]");
    return new Set(Array.isArray(raw) ? raw.filter((p): p is string => typeof p === "string") : []);
  } catch {
    return new Set();
  }
}

let done: ReadonlySet<string> = loadDone();
const listeners = new Set<() => void>();

export function toggleDone(path: string): void {
  const next = new Set(done);
  if (!next.delete(path)) next.add(path);
  done = new Set([...next].slice(-MAX_DONE));
  writeStored(DONE_KEY, JSON.stringify([...done]));
  listeners.forEach((listener) => listener());
}

export function useDone(): ReadonlySet<string> {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => done,
  );
}

function loadPlaces(): [string, Place][] {
  try {
    const raw: unknown = JSON.parse(readStored(PLACES_KEY) ?? "[]");
    if (!Array.isArray(raw)) return [];
    return raw.filter(
      (e): e is [string, Place] =>
        Array.isArray(e) && typeof e[0] === "string" && typeof e[1]?.ratio === "number" && typeof e[1]?.title === "string",
    );
  } catch {
    return [];
  }
}

export function readPlace(path: string): Place | null {
  return loadPlaces().find(([p]) => p === path)?.[1] ?? null;
}

/** Null forgets it. Worth coming back to: past the beginning, before the end. */
export function keepPlace(path: string, place: Place | null): void {
  const others = loadPlaces().filter(([p]) => p !== path);
  const worth = place !== null && place.ratio > 0.15 && place.ratio < 0.92;
  writeStored(PLACES_KEY, JSON.stringify([...others, ...(worth ? [[path, place]] : [])].slice(-MAX_PLACES)));
}
