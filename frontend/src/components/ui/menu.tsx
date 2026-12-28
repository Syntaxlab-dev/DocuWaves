import { useEffect, useRef, useState, type ReactNode } from "react";
import { ChevronDown } from "lucide-react";
import { Button, type ButtonProps } from "@/components/ui/button";
import { cn } from "@/lib/utils";

/**
 * A button that opens a small panel under it: for the actions that matter
 * now and then and would otherwise stand in a row next to the ones that
 * matter always. Closes on Escape (focus back on the button), on a click
 * beside it, and on a click on any link or button inside that isn't marked
 * `data-keep-open`.
 *
 * Ordinary links and buttons in a labelled group, not role="menu": that
 * role promises arrow-key behaviour, and Tab already works here.
 */
export function Menu({
  label,
  icon,
  children,
  align = "left",
  className,
  hideLabel = false,
  ...button
}: {
  label: string;
  icon?: ReactNode;
  children: ReactNode;
  align?: "left" | "right";
  /** Classes for the panel. */
  className?: string;
  /** Icon only, the label read out and shown as a tooltip. */
  hideLabel?: boolean;
} & Pick<ButtonProps, "variant" | "size">) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => !box.current?.contains(e.target as Node) && setOpen(false);
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      e.stopPropagation();
      setOpen(false);
      trigger.current?.focus();
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey, true);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey, true);
    };
  }, [open]);

  return (
    <div ref={box} className="relative">
      <Button
        ref={trigger}
        type="button"
        variant="outline"
        size="sm"
        {...button}
        aria-expanded={open}
        aria-label={hideLabel ? label : undefined}
        title={hideLabel ? label : undefined}
        onClick={() => setOpen((v) => !v)}
      >
        {icon}
        {!hideLabel && label}
        {!hideLabel && <ChevronDown className="h-3.5 w-3.5 opacity-70" aria-hidden="true" />}
      </Button>
      {open && (
        <div
          role="group"
          aria-label={label}
          onClick={(e) => {
            const hit = (e.target as HTMLElement).closest("a, button");
            if (hit && !hit.hasAttribute("data-keep-open")) setOpen(false);
          }}
          className={cn(
            "pop-in absolute z-40 mt-1.5 w-64 max-w-[calc(100vw-2rem)] rounded-xl border border-[var(--border)] bg-[var(--surface)] p-1.5 shadow-[var(--shadow-pop)]",
            align === "right" ? "right-0" : "left-0",
            className,
          )}
        >
          {children}
        </div>
      )}
    </div>
  );
}

/** The look of one entry; put it on an <a>, <Link> or <button>. */
export const menuItemClass =
  "flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-sm text-[var(--ink)] hover:bg-[var(--surface-2)] disabled:opacity-60 [&_svg]:h-4 [&_svg]:w-4 [&_svg]:shrink-0 [&_svg]:text-[var(--muted)]";
