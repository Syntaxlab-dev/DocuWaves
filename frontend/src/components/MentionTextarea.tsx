import { useEffect, useRef, useState, type ComponentProps } from "react";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";

let known: Promise<string[]> | null = null;
/** Asked once per visit: accounts come and go far more rarely than notes. */
function people(): Promise<string[]> {
  known ??= api
    .adminPeople()
    .then((r) => r.people)
    .catch(() => {
      known = null;
      return [];
    });
  return known;
}

/**
 * A text field that offers the authors' names after an "@" (backend
 * services/mentions.py). The names stand under the field as ordinary buttons,
 * so they work by keyboard, by touch and with a screen reader alike.
 */
export function MentionTextarea({
  value,
  onValue,
  ...rest
}: { value: string; onValue: (value: string) => void } & Omit<ComponentProps<typeof Textarea>, "value" | "onChange">) {
  const [names, setNames] = useState<string[]>([]);
  const [typed, setTyped] = useState<string | null>(null);
  const field = useRef<HTMLTextAreaElement>(null);
  const asking = value.includes("@");
  useEffect(() => {
    if (asking) void people().then(setNames);
  }, [asking]);

  const offered =
    typed === null ? [] : names.filter((name) => name.toLowerCase().startsWith(typed.toLowerCase()) && name !== typed).slice(0, 6);

  function look(text: string, caret: number) {
    setTyped(/(?:^|[^\w.+-])@([^\s@]*)$/.exec(text.slice(0, caret))?.[1] ?? null);
  }

  function take(name: string) {
    const caret = field.current?.selectionStart ?? value.length;
    const before = value.slice(0, caret).replace(/@[^\s@]*$/, `@${name} `);
    onValue(before + value.slice(caret));
    setTyped(null);
    requestAnimationFrame(() => {
      field.current?.focus();
      field.current?.setSelectionRange(before.length, before.length);
    });
  }

  return (
    <div>
      <Textarea
        {...rest}
        ref={field}
        value={value}
        onChange={(e) => {
          onValue(e.target.value);
          look(e.target.value, e.target.selectionStart);
        }}
      />
      {offered.length > 0 && (
        <div className="mt-1 flex flex-wrap gap-1">
          {offered.map((name) => (
            <button
              key={name}
              type="button"
              onClick={() => take(name)}
              className="rounded-full border border-[var(--border)] bg-[var(--surface)] px-2 py-0.5 text-xs text-[var(--ink)] hover:border-[var(--accent)]"
            >
              @{name}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
