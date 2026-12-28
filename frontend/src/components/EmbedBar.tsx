import { ArrowLeft, ExternalLink, Search } from "lucide-react";
import { useLocation, useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { embedded } from "@/lib/embed";
import { useI18n } from "@/lib/i18n";

/** What stands in for the header inside another site: for the help window
 *  the way back, the search and the way out; for a single page nothing. */
export function EmbedBar({ onSearch }: { onSearch: () => void }) {
  const { t } = useI18n();
  const { pathname, hash } = useLocation();
  const navigate = useNavigate();
  if (embedded !== "help") return null;
  return (
    <div className="sticky top-0 z-30 flex items-center gap-1 border-b border-[var(--border)] bg-[var(--surface)] px-3 py-2">
      <Button variant="ghost" size="icon" aria-label={t("common.back")} title={t("common.back")} onClick={() => navigate(-1)}>
        <ArrowLeft className="h-4 w-4" />
      </Button>
      <button
        type="button"
        onClick={onSearch}
        className="flex h-9 flex-1 items-center gap-2 rounded-full border border-[var(--border)] bg-[var(--bg)] px-4 text-left text-sm text-[var(--muted)] hover:border-[var(--accent)]"
      >
        <Search className="h-4 w-4" aria-hidden="true" />
        {t("nav.search")}
      </button>
      <Button variant="ghost" size="icon" asChild>
        <a href={pathname + hash} target="_blank" rel="noopener" aria-label={t("embed.openFull")} title={t("embed.openFull")}>
          <ExternalLink className="h-4 w-4" />
        </a>
      </Button>
    </div>
  );
}

/** Under an embedded page: where it comes from, and the whole of it. */
export function EmbedSource() {
  const { t } = useI18n();
  const { pathname, hash } = useLocation();
  if (embedded !== "page") return null;
  return (
    <p className="border-t border-[var(--border)] px-4 py-3 text-center text-sm">
      <a href={pathname + hash} target="_blank" rel="noopener" className="text-[var(--accent)] hover:underline">
        {t("embed.openFull")}
      </a>
    </p>
  );
}
