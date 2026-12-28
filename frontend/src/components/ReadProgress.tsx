import { useEffect, useState } from "react";
import { ArrowDown, Check, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useI18n } from "@/lib/i18n";
import { keepPlace, readPlace, toggleDone, useDone, type Place } from "@/lib/readProgress";

/** Ticks a page off, for working through a guide or a course. The contents
 *  show the ticks and how many there are (DocsSidebar.tsx). */
export function DoneButton({ path }: { path: string }) {
  const { t } = useI18n();
  const done = useDone().has(path);
  return (
    <Button
      type="button"
      variant="outline"
      size="sm"
      aria-pressed={done}
      onClick={() => toggleDone(path)}
      className={`reader-chrome ${done ? "border-[var(--success)] text-[var(--success)]" : ""}`}
    >
      <Check className="h-4 w-4" aria-hidden="true" />
      {t(done ? "done.yes" : "done.mark")}
    </Button>
  );
}

/** How far the reader is: the share of the page above the window, and the
 *  last heading that has gone past. */
function measure(): Place | null {
  const room = document.documentElement.scrollHeight - window.innerHeight;
  // Not worth finding again on a page that is two screens long.
  if (room < window.innerHeight * 1.5) return null;
  let last: HTMLElement | null = null;
  for (const heading of document.querySelectorAll<HTMLElement>(".markdown-body :is(h2, h3)[id]")) {
    if (heading.getBoundingClientRect().top > 140) break;
    last = heading;
  }
  const title = (last?.firstChild?.textContent ?? "").trim();
  return { ratio: Math.min(1, window.scrollY / room), id: last?.id ?? "", title };
}

/**
 * Remembers where a reader stopped on a long page and offers to go on from
 * there. Offered, not done: opening a page in its middle would be a surprise
 * to whoever came to start over.
 */
export function ContinueReading({ path }: { path: string }) {
  const { t } = useI18n();
  const [offer, setOffer] = useState<Place | null>(null);

  useEffect(() => {
    // An address that names a place, or a Back that restored one, wins.
    const settled = window.setTimeout(() => {
      if (!window.location.hash && window.scrollY < 200) setOffer(readPlace(path));
    }, 150);
    let timer = 0;
    let place: Place | null | undefined;
    const onScroll = () => {
      if (window.scrollY > 600) setOffer(null);
      timer ||= window.setTimeout(() => {
        timer = 0;
        place = measure();
      }, 400);
    };
    const keep = () => place !== undefined && keepPlace(path, place);
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("pagehide", keep);
    return () => {
      window.clearTimeout(settled);
      window.clearTimeout(timer);
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("pagehide", keep);
      keep();
    };
  }, [path]);

  if (!offer) return null;
  return (
    <div className="reader-chrome pop-in fixed inset-x-0 bottom-4 z-30 mx-auto flex w-fit max-w-[calc(100vw-2rem)] items-center rounded-full border border-[var(--border)] bg-[var(--surface)] text-sm shadow-[var(--shadow-pop)]">
      <button
        type="button"
        className="flex min-w-0 items-center gap-2 rounded-l-full py-2.5 pr-2 pl-4 hover:text-[var(--accent)]"
        onClick={() => {
          setOffer(null);
          const heading = offer.id ? document.getElementById(offer.id) : null;
          if (heading) heading.scrollIntoView({ behavior: "smooth" });
          else window.scrollTo({ top: offer.ratio * (document.documentElement.scrollHeight - window.innerHeight), behavior: "smooth" });
        }}
      >
        <ArrowDown className="h-4 w-4 shrink-0" aria-hidden="true" />
        <span className="truncate">
          {offer.title ? t("continue.at").replace("{title}", offer.title) : t("continue.plain")}
        </span>
      </button>
      <button
        type="button"
        aria-label={t("reader.close")}
        className="mr-1 rounded-full p-2 text-[var(--muted)] hover:text-[var(--ink)]"
        onClick={() => setOffer(null)}
      >
        <X className="h-4 w-4" />
      </button>
    </div>
  );
}
