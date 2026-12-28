import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { FileText, Link2, Tag } from "lucide-react";
import { api, type PageRef } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { useContentLang } from "@/lib/lang";
import { useDocPath } from "@/lib/version";

/** A page's topics, each leading to everything else about it. */
export function PageTags({ tags }: { tags?: string[] }) {
  const { t } = useI18n();
  const { path } = useContentLang();
  if (!tags?.length) return null;
  return (
    <ul aria-label={t("tags.title")} className="-mt-4 mb-8 flex flex-wrap gap-2 print:hidden">
      {tags.map((tag) => (
        <li key={tag}>
          <Link
            to={path(`/tags?tag=${encodeURIComponent(tag)}`)}
            className="inline-flex items-center gap-1 rounded-full bg-[var(--surface-2)] px-2.5 py-1 text-xs text-[var(--muted)] hover:text-[var(--accent)]"
          >
            <Tag className="h-3 w-3" aria-hidden="true" />
            {tag}
          </Link>
        </li>
      ))}
    </ul>
  );
}

/**
 * Where to go on from here: pages about the same thing, and pages that link
 * to this one (backend services/page_relations.py). Loaded after the page,
 * and simply absent when there is nothing to say.
 */
export function RelatedPages({ project, page, version }: { project: string; page: string; version?: string }) {
  const { t } = useI18n();
  const { lang, path } = useContentLang();
  const docPath = useDocPath();
  const [found, setFound] = useState<{ related: PageRef[]; linked_from: PageRef[] } | null>(null);

  useEffect(() => {
    let current = true;
    setFound(null);
    api
      .publicRelated(project, page, lang, version)
      .then((r) => current && setFound(r))
      .catch(() => {});
    return () => {
      current = false;
    };
  }, [project, page, lang, version]);

  if (!found || (found.related.length === 0 && found.linked_from.length === 0)) return null;
  // Inside this project the reader stays in the version being read.
  const to = (p: PageRef) =>
    p.project_slug === project
      ? docPath(p.project_slug, `/pages/${p.page_slug}`)
      : path(`/p/${p.project_slug}/pages/${p.page_slug}`);

  // A page that is already offered as related is not worth a second line.
  const linkedFrom = found.linked_from.filter(
    (p) => !found.related.some((r) => r.project_slug === p.project_slug && r.page_slug === p.page_slug),
  );

  const list = (title: string, pages: PageRef[], Icon: typeof FileText) =>
    pages.length > 0 && (
      <section>
        <h2 className="text-sm font-semibold">{title}</h2>
        <ul className="mt-2 space-y-1.5 text-sm">
          {pages.map((p) => (
            <li key={`${p.project_slug}/${p.page_slug}`}>
              <Link to={to(p)} className="inline-flex items-baseline gap-2 hover:text-[var(--accent)]">
                <Icon className="h-3.5 w-3.5 shrink-0 self-center text-[var(--muted)]" aria-hidden="true" />
                {p.title}
                {p.project_slug !== project && <span className="text-xs text-[var(--muted)]">{p.project_name}</span>}
              </Link>
            </li>
          ))}
        </ul>
      </section>
    );

  return (
    <div className="mt-10 grid gap-8 border-t border-[var(--border)] pt-6 sm:grid-cols-2 print:hidden">
      {list(t("related.title"), found.related, FileText)}
      {list(t("related.linkedFrom"), linkedFrom, Link2)}
    </div>
  );
}
