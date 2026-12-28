import { Fragment } from "react";
import { Link } from "react-router-dom";
import { ChevronRight } from "lucide-react";
import { useI18n } from "@/lib/i18n";

/** The way back up from a category or a page: the project, then every
 *  section around it. The current place is the heading right below, so it
 *  isn't repeated here. */
export function Breadcrumb({ items }: { items: { label: string; to: string }[] }) {
  const { t } = useI18n();
  return (
    <nav aria-label={t("category.breadcrumb")} className="flex flex-wrap items-center gap-1 text-sm text-[var(--muted)]">
      {items.map((item, index) => (
        <Fragment key={item.to}>
          {index > 0 && <ChevronRight className="h-3.5 w-3.5 opacity-70" aria-hidden="true" />}
          <Link to={item.to} className="hover:text-[var(--accent)]">
            {item.label}
          </Link>
        </Fragment>
      ))}
    </nav>
  );
}
