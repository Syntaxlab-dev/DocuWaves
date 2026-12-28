import { EntityIcon } from "@/components/EntityIcon";
import { cn } from "@/lib/utils";

/** A project's or category's icon on a tinted square, so an emoji, a line
 *  icon and a missing icon all take the same place in a list. Without an
 *  icon, the name's first letter stands in. `color` is a project's own
 *  colour from _project.yml. */
export function IconTile({
  icon,
  name,
  color,
  size = "md",
}: {
  icon?: string | null;
  name: string;
  color?: string;
  size?: "sm" | "md" | "lg";
}) {
  const tint = color && /^#(?:[0-9a-f]{3}|[0-9a-f]{6})$/i.test(color) ? color : undefined;
  return (
    <span
      aria-hidden="true"
      style={tint ? { background: `color-mix(in srgb, ${tint} 18%, var(--surface))` } : undefined}
      className={cn(
        "grid shrink-0 place-items-center bg-[var(--accent-soft)] font-semibold leading-none text-[var(--accent)]",
        size === "sm" && "h-7 w-7 rounded-md text-sm",
        size === "md" && "h-11 w-11 rounded-xl text-xl",
        size === "lg" && "h-14 w-14 rounded-2xl text-3xl",
      )}
    >
      {icon ? (
        <EntityIcon icon={icon} className={size === "lg" ? "h-7 w-7" : size === "md" ? "h-5 w-5" : "h-4 w-4"} />
      ) : (
        name.trim().charAt(0).toUpperCase()
      )}
    </span>
  );
}
