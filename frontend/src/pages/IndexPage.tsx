import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Tag } from "lucide-react";
import { FallbackBadge } from "@/components/FallbackBadge";
import { api, type IndexEntry } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { useContentLang } from "@/lib/lang";
import { byLetter, tagCounts } from "@/lib/pageIndex";
import { useDocumentTitle } from "@/lib/site";

/**
 * Every page by what it is called (/a-z) or by what it is about (/tags):
 * two ways through the same list, for a reader who knows the word but not
 * the project or category it was filed under.
 */
export function IndexPage({ by }: { by: "letter" | "tag" }) {
  const { t, lang: uiLang } = useI18n();
  const { lang, path } = useContentLang();
  const [params] = useSearchParams();
  const project = params.get("project") ?? "";
  const tag = params.get("tag") ?? "";
  const [pages, setPages] = useState<IndexEntry[] | null>(null);

  const title = by === "letter" ? t("az.title") : tag || t("tags.title");
  useDocumentTitle(title);

  useEffect(() => {
    let current = true;
    setPages(null);
    api
      .publicIndex(lang, project || undefined)
      .then((r) => current && setPages(r.pages))
      .catch(() => current && setPages([]));
    return () => {
      current = false;
    };
  }, [lang, project]);

  const letters = useMemo(() => byLetter(pages ?? [], uiLang), [pages, uiLang]);
  const tags = useMemo(() => tagCounts(pages ?? [], uiLang), [pages, uiLang]);
  const tagged = (pages ?? []).filter((p) => p.tags.some((name) => name.toLowerCase() === tag.toLowerCase()));
  const tagPath = (name: string) =>
    path(`/tags?tag=${encodeURIComponent(name)}${project ? `&project=${encodeURIComponent(project)}` : ""}`);

  const list = (entries: IndexEntry[]) => (
    <ul className="mt-3 grid gap-x-8 gap-y-2 sm:grid-cols-2">
      {entries.map((p) => (
        <li key={`${p.project_slug}/${p.page_slug}`}>
          <Link to={path(`/p/${p.project_slug}/pages/${p.page_slug}`)} className="group block">
            <span className="flex items-center font-medium group-hover:text-[var(--accent)]">
              {p.title}
              {p.fallback && <FallbackBadge language={p.language} />}
            </span>
            <span className="block text-xs text-[var(--muted)]">
              {p.project_name} › {p.category_name}
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );

  return (
    <div className="mx-auto max-w-4xl px-4 py-10 pb-20">
      <h1 className="flex items-center gap-3 text-3xl font-bold tracking-tight">
        {by === "tag" && tag && <Tag className="h-6 w-6 text-[var(--muted)]" aria-hidden="true" />}
        {title}
      </h1>
      <p className="mt-2 text-sm">
        {by === "tag" && tag ? (
          <Link to={path("/tags")} className="text-[var(--accent)] hover:underline">
            {t("tags.all")}
          </Link>
        ) : (
          <Link to={path(by === "letter" ? "/tags" : "/a-z")} className="text-[var(--accent)] hover:underline">
            {t(by === "letter" ? "tags.title" : "az.title")}
          </Link>
        )}
      </p>

      {pages === null && <p className="mt-8 text-[var(--muted)]">{t("common.loading")}</p>}

      {pages !== null && by === "letter" && (
        <>
          <nav aria-label={t("az.letters")} className="mt-6 flex flex-wrap gap-1.5">
            {letters.map(([letter]) => (
              <a
                key={letter}
                href={`#${letter === "#" ? "other" : letter}`}
                className="grid h-8 min-w-8 place-items-center rounded-md border border-[var(--border)] px-2 text-sm font-medium hover:text-[var(--accent)]"
              >
                {letter}
              </a>
            ))}
          </nav>
          {letters.length === 0 && <p className="mt-8 text-[var(--muted)]">{t("search.empty")}</p>}
          {letters.map(([letter, entries]) => (
            <section key={letter} id={letter === "#" ? "other" : letter} className="mt-8 scroll-mt-24">
              <h2 className="border-b border-[var(--border)] pb-1 text-xl font-semibold">{letter}</h2>
              {list(entries)}
            </section>
          ))}
        </>
      )}

      {pages !== null && by === "tag" && !tag && (
        <>
          {tags.length === 0 && <p className="mt-8 text-[var(--muted)]">{t("tags.none")}</p>}
          <ul className="mt-6 flex flex-wrap gap-2">
            {tags.map(([name, count]) => (
              <li key={name}>
                <Link
                  to={tagPath(name)}
                  className="inline-flex items-center gap-2 rounded-full border border-[var(--border)] bg-[var(--surface)] px-3.5 py-1.5 hover:text-[var(--accent)]"
                >
                  {name}
                  <span className="text-xs tabular-nums text-[var(--muted)]">{count}</span>
                </Link>
              </li>
            ))}
          </ul>
        </>
      )}

      {pages !== null && by === "tag" && tag && (
        <div className="mt-6">
          {tagged.length === 0 ? <p className="text-[var(--muted)]">{t("search.empty")}</p> : list(tagged)}
        </div>
      )}
    </div>
  );
}
