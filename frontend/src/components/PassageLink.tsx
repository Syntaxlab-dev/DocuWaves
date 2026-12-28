import { useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import { Check, Link2 } from "lucide-react";
import { writeToClipboard } from "@/components/CopyButton";
import { useI18n } from "@/lib/i18n";
import { fragmentForRange, rangeForFragment } from "@/lib/textAnchor";

const HIGHLIGHT = "passage";

/** The text of the page itself, never of a block inside something else. */
const pageText = () => document.querySelector<HTMLElement>(".markdown-body");

function markPassage(hash: string): boolean {
  const body = pageText();
  const range = body && rangeForFragment(body, hash);
  if (!range) return false;
  if ("highlights" in CSS) CSS.highlights.set(HIGHLIGHT, new Highlight(range));
  else {
    // Selected instead of coloured: older browsers can do that much.
    const selection = window.getSelection();
    selection?.removeAllRanges();
    selection?.addRange(range);
  }
  return true;
}

function clearPassage() {
  if ("highlights" in CSS) CSS.highlights.delete(HIGHLIGHT);
}

/**
 * Links to a marked passage, both ways: marking text offers a link to it, and
 * an address with one (lib/textAnchor.ts) shows and marks the passage.
 */
export function PassageLink({ ready }: { ready: unknown }) {
  const { t } = useI18n();
  const { hash } = useLocation();
  const [spot, setSpot] = useState<{ x: number; y: number; hash: string } | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!hash.startsWith("#text=")) return;
    let scrolled = false;
    const show = () => {
      if (!markPassage(hash) || scrolled) return;
      scrolled = true;
      const range = rangeForFragment(pageText()!, hash);
      const start = range?.startContainer.parentElement;
      // Behind a tab or folded text: opened by its own button, so only the
      // surroundings can be scrolled to.
      start?.closest("details")?.setAttribute("open", "");
      const box = range?.getBoundingClientRect();
      if (box?.height) window.scrollTo({ top: window.scrollY + box.top - window.innerHeight / 3 });
      else start?.scrollIntoView({ block: "center" });
    };
    // Colours for code and formulas arrive later and replace the text the
    // mark was on.
    const timers = [0, 400, 1500].map((wait) => window.setTimeout(show, wait));
    return () => {
      timers.forEach(window.clearTimeout);
      clearPassage();
    };
  }, [hash, ready]);

  useEffect(() => {
    let timer = 0;
    const look = () => {
      const selection = window.getSelection();
      const body = pageText();
      const range = selection && selection.rangeCount && !selection.isCollapsed ? selection.getRangeAt(0) : null;
      if (!range || !body?.contains(range.commonAncestorContainer) || document.activeElement?.closest("input, textarea")) {
        setSpot(null);
        return;
      }
      const fragment = fragmentForRange(body, range);
      const boxes = range.getClientRects();
      const last = boxes[boxes.length - 1];
      if (!fragment || !last) return setSpot(null);
      setCopied(false);
      setSpot({ x: Math.min(last.right, window.innerWidth - 190), y: last.bottom + 10, hash: fragment });
    };
    const later = () => {
      window.clearTimeout(timer);
      timer = window.setTimeout(look, 250);
    };
    const hide = () => setSpot(null);
    document.addEventListener("selectionchange", later);
    window.addEventListener("scroll", hide, { passive: true });
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener("selectionchange", later);
      window.removeEventListener("scroll", hide);
    };
  }, []);

  if (!spot) return null;
  return (
    <button
      type="button"
      className="reader-chrome pop-in fixed z-40 flex items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-1.5 text-sm shadow-[var(--shadow-pop)] hover:text-[var(--accent)]"
      style={{ left: Math.max(8, spot.x), top: Math.min(spot.y, window.innerHeight - 48) }}
      // Pressing a button would otherwise clear the selection first.
      onMouseDown={(e) => e.preventDefault()}
      onClick={async () => {
        const { origin, pathname, search } = window.location;
        setCopied(await writeToClipboard(origin + pathname + search + spot.hash));
      }}
    >
      {copied ? <Check className="h-4 w-4" aria-hidden="true" /> : <Link2 className="h-4 w-4" aria-hidden="true" />}
      <span role="status">{t(copied ? "page.copied" : "passage.copy")}</span>
    </button>
  );
}
