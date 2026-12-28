import { createContext, useContext, useState, type InputHTMLAttributes, type ReactNode } from "react";
import { useI18n } from "@/lib/i18n";
import { readTicks, writeTicks } from "@/lib/checklist";

type State = { ticked: Set<string>; toggle: (key: string) => void };

const ChecklistState = createContext<State | null>(null);
/** The text of the list item a checkbox is in: what a tick is kept under. */
export const ChecklistItem = createContext("");

/**
 * A task list after `<!-- checklist -->`: the reader ticks it off, and the
 * ticks stay in their browser.
 */
export function Checklist({ children }: { children: ReactNode }) {
  const { t } = useI18n();
  const page = window.location.pathname;
  const [ticked, setTicked] = useState(() => new Set(readTicks(page)));

  function keep(next: Set<string>) {
    setTicked(next);
    writeTicks(page, [...next]);
  }

  function toggle(key: string) {
    // Read again: another list on the same page keeps its ticks there too.
    const next = new Set(readTicks(page));
    if (!next.delete(key)) next.add(key);
    keep(next);
  }

  return (
    <ChecklistState.Provider value={{ ticked, toggle }}>
      <div className="checklist-block">
        {children}
        {ticked.size > 0 && (
          <button type="button" className="checklist-reset" onClick={() => keep(new Set())}>
            {t("blocks.checklistReset")}
          </button>
        )}
      </div>
    </ChecklistState.Provider>
  );
}

/** Every checkbox in a page: fixed as written, except in a checklist. */
export function TaskCheckbox(props: InputHTMLAttributes<HTMLInputElement>) {
  const state = useContext(ChecklistState);
  const key = useContext(ChecklistItem);
  if (!state || !key || props.type !== "checkbox") return <input {...props} />;
  return (
    <input
      type="checkbox"
      aria-label={key}
      // What the author ticked stays ticked: it says "already done for you".
      checked={Boolean(props.checked) || state.ticked.has(key)}
      disabled={Boolean(props.checked)}
      onChange={() => state.toggle(key)}
    />
  );
}
