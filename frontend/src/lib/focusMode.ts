/** Only the text: header, contents and everything around the page out of the
 *  way (index.css, `html[data-focus]`). Lasts until the reader leaves it or
 *  the documentation; not remembered, so nobody arrives without a menu. */
import { useSyncExternalStore } from "react";

const listeners = new Set<() => void>();

export function setFocusMode(on: boolean): void {
  document.documentElement.toggleAttribute("data-focus", on);
  listeners.forEach((listener) => listener());
}

export function useFocusMode(): boolean {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => document.documentElement.hasAttribute("data-focus"),
  );
}
