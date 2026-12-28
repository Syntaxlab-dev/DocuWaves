import { useCallback, useEffect, useMemo, useState } from "react";
import { useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Languages } from "lucide-react";
import { ApiError, api, wantsPassword, type Category, type Page, type Project, type ProjectNav, type VersionInfo } from "@/lib/api";
import { Breadcrumb } from "@/components/Breadcrumb";
import { MarkdownView } from "@/components/MarkdownView";
import { PageFeedback } from "@/components/PageFeedback";
import { ContinueReading, DoneButton } from "@/components/ReadProgress";
import { FocusMode } from "@/components/FocusMode";
import { PageMenu, comparableVersions } from "@/components/PageMenu";
import { PassageLink } from "@/components/PassageLink";
import { PageNotices, StatusBadge } from "@/components/PageStatus";
import { PrintLinks } from "@/components/PrintLinks";
import { ProjectPassword } from "@/components/ProjectPassword";
import { ReadAloud } from "@/components/ReadAloud";
import { VersionChanges } from "@/components/VersionChanges";
import { PrintSource } from "@/components/PrintSource";
import { DocsShell } from "@/components/DocsShell";
import { NotFound } from "@/components/NotFound";
import { PageTags, RelatedPages } from "@/components/PageExtras";
import { PageFooterNav } from "@/components/PageFooterNav";
import { FeedLink } from "@/components/FeedLink";
import { TableOfContents } from "@/components/TableOfContents";
import { collectHeadings } from "@/lib/headings";
import { formatIsoDate } from "@/lib/dates";
import { useCountedView } from "@/lib/pageViews";
import { readingTime } from "@/lib/reading";
import { useProjectNav, type NavStatus } from "@/lib/nav";
import { useI18n } from "@/lib/i18n";
import { languageName, useContentLang } from "@/lib/lang";
import { useDocPath, useReportProjectVersion } from "@/lib/version";
import { useGlossary } from "@/lib/glossary";
import { PrintMargins } from "@/lib/printBranding";
import { siteText, useDocumentTitle, useSite } from "@/lib/site";
import { BackToTop, BookmarkButton, ReaderSettings, ReadingProgress } from "@/components/ReaderTools";
import { recordRead } from "@/lib/readerHistory";

/** Below this, a contents list is just the page's own outline restated --
 *  one entry is never worth a column, and two is where it starts telling a
 *  reader something the text above the fold didn't already. */
const MIN_TOC_HEADINGS = 2;

/** The section a page sits in, from the tree alone: known before the page
 *  itself has arrived, so the contents can already show where it is. */
function sectionOf(nav: ProjectNav | null, pageSlug: string | undefined): string | undefined {
  return nav?.categories.find((c) => c.pages.some((p) => p.slug === pageSlug))?.slug;
}

export function PublicPage() {
  const navigate = useNavigate();
  const { projectSlug, pageSlug, version } = useParams<{
    projectSlug: string;
    pageSlug: string;
    version: string;
  }>();
  const { hash, pathname } = useLocation();
  const { t, lang: uiLang } = useI18n();
  const { site } = useSite();
  const { lang } = useContentLang();
  const docPath = useDocPath();
  const { nav, status: navStatus } = useProjectNav(projectSlug, lang, version);
  const glossary = useGlossary(projectSlug, lang, version);
  const [data, setData] = useState<{
    project: Project;
    category: Category;
    page: Page & { fallback: boolean };
    image_sizes: Record<string, [number, number]>;
    versions: VersionInfo | null;
    last_updated: string;
  } | null>(null);
  const [search] = useSearchParams();
  // By address, so the voice stops when the reader goes to another page.
  const [listeningTo, setListeningTo] = useState("");
  const stopListening = useCallback(() => setListeningTo(""), []);
  const [pageStatus, setPageStatus] = useState<NavStatus>("loading");

  useEffect(() => {
    if (!projectSlug || !pageSlug) return;
    let current = true;
    setData(null);
    setPageStatus("loading");
    api
      .publicGetPage(projectSlug, pageSlug, lang, version)
      .then((result) => {
        if (!current) return;
        if (result.page.slug !== pageSlug) {
          // The page was renamed and the API followed its redirect
          // (backend services/page_redirects.py): put the new address in
          // the bar, so it is the one that gets bookmarked and shared.
          const { pathname, search, hash } = window.location;
          const moved = pathname.slice(0, pathname.lastIndexOf("/") + 1) + result.page.slug;
          navigate(moved + search + hash, { replace: true });
          return;
        }
        setData(result);
        setPageStatus("ready");
      })
      .catch((error) => {
        if (!current) return;
        // The tree is refused in the same way, and that decides what is shown.
        if (wantsPassword(error)) return;
        setPageStatus(error instanceof ApiError && error.status === 404 ? "notfound" : "failed");
      });
    return () => {
      current = false;
    };
    // lang included: switching language keeps the reader on this same page
    // (the slug is shared by its translations) and reloads its content.
    // version likewise -- the same slug in another version is another file.
  }, [projectSlug, pageSlug, lang, version, navigate]);

  // `versions.available` here is the versions this page is PUBLISHED in, so
  // the switcher can stay on the page where it exists and land on the
  // version's home where it doesn't -- never on a 404.
  useReportProjectVersion({
    projectSlug: projectSlug ?? "",
    version: version ?? "",
    tail: pageSlug ? `/pages/${pageSlug}` : "",
    info: data?.versions ?? null,
  });

  // Before the early returns below -- a hook can't sit behind a condition.
  // Undefined while loading, which just leaves the site name in the tab.
  useDocumentTitle(data?.page.title);

  // What this browser remembers as read: the address as it stands (so a
  // version or language prefix comes along), once the page is really there.
  const readEntry = useMemo(
    () =>
      data && data.page.slug === pageSlug
        ? { path: pathname, title: data.page.title, context: `${data.project.name} › ${data.category.name}` }
        : null,
    [data, pageSlug, pathname],
  );
  useEffect(() => {
    if (readEntry) recordRead(readEntry);
  }, [readEntry]);

  useCountedView(readEntry ? data?.project.slug : undefined, data?.page.slug, data?.page.language ?? "");

  const headings = useMemo(() => (data ? collectHeadings(data.page.markdown_content) : []), [data]);

  useEffect(() => {
    if (!data || !hash) return;
    // A deep link into a section arrives before the Markdown does: by the
    // time the heading exists the browser has long since given up trying to
    // scroll to the fragment on its own.
    document.getElementById(decodeURIComponent(hash.slice(1)))?.scrollIntoView();
  }, [data, hash]);

  if (navStatus === "locked") return <ProjectPassword projectSlug={projectSlug ?? ""} />;
  if (pageStatus === "notfound" || navStatus === "notfound") return <NotFound />;
  if (pageStatus === "failed" || navStatus === "failed")
    return <p className="mx-auto max-w-5xl px-4 py-8 text-[var(--muted)]">{t("common.error")}</p>;
  if (!data || !nav) return <DocsShell nav={nav} activePageSlug={pageSlug} activeCategorySlug={sectionOf(nav, pageSlug)} loading />;

  const compared = search.get("compare") ?? "";
  const comparing = data.versions !== null && comparableVersions(data.versions).includes(compared);
  const showToc = !comparing && headings.length >= MIN_TOC_HEADINGS;

  const readingMinutes = readingTime(data.page.markdown_content);

  return (
    <DocsShell
      nav={nav}
      activeCategorySlug={data.category.slug}
      activePageSlug={data.page.slug}
      aside={showToc ? <TableOfContents headings={headings} variant="column" /> : undefined}
    >
      <ReadingProgress />
      <BackToTop />
      <FocusMode />
      <PassageLink ready={data} />
      {!comparing && <ContinueReading key={pathname} path={pathname} />}
      {listeningTo === pathname && !comparing && <ReadAloud lang={data.page.language || lang || uiLang} onClose={stopListening} />}
      <div className="flex min-h-8 items-center justify-between gap-3">
        <Breadcrumb
          items={[
            { label: data.project.name, to: docPath(data.project.slug, "") },
            { label: data.category.name, to: docPath(data.project.slug, `/c/${data.category.slug}`) },
          ]}
        />
        <div className="flex shrink-0 items-center">
          {readEntry && <BookmarkButton entry={readEntry} />}
          <ReaderSettings />
          <PageMenu
            title={data.page.title}
            markdown={data.page.markdown_content}
            isPrivate={Boolean(data.project.private)}
            versions={data.versions}
            onListen={() => setListeningTo(pathname)}
          />
        </div>
      </div>
      <h1 className="mt-3 text-3xl font-bold tracking-tight sm:text-[2.5rem] sm:leading-[1.15]">{data.page.title}
        <StatusBadge status={data.page.meta?.status} />
      </h1>
      {/* One quiet line under the title: how long, how current, who checked
          it -- what a reader weighs before starting, not after finishing.
          The date comes from the content repo's own log, not from the
          page's `updated_at` column -- that one moves whenever the index is
          rebuilt, which would tell a reader the page changed on a day
          nothing about it did. A date and nothing else: who changed it,
          why, and the diff all stay behind the admin login.
          The review is a modest claim (a named person read this text on a
          named day), so it gets no icon, badge or colour. Both halves or
          nothing: a name without a date says nothing about whether the
          check is recent. */}
      <p className="mt-3 mb-8 flex flex-wrap gap-x-4 gap-y-1 text-sm text-[var(--muted)]">
        {readingMinutes > 0 && <span>{t("page.readingTime").replace("{n}", String(readingMinutes))}</span>}
        {data.last_updated && (
          <span>
            {t("page.lastUpdated")} <time dateTime={data.last_updated}>{formatIsoDate(data.last_updated, uiLang)}</time>
          </span>
        )}
        {data.page.reviewed_by && data.page.reviewed_at && (
          <span>
            {t("page.reviewedBy")
              .replace("{name}", data.page.reviewed_by)
              .replace("{date}", formatIsoDate(data.page.reviewed_at, uiLang))}
          </span>
        )}
        {data.page.meta?.owner && <span>{t("page.owner").replace("{name}", data.page.meta.owner)}</span>}
      </p>
      <PageNotices meta={data.page.meta} />
      <PageTags tags={data.page.meta?.tags} />
      {/* Between the title and the text, where it is read before the page
          is: what follows is not in the language that was asked for, and
          saying so plainly is the whole point -- the alternative would be
          either a 404 over a translation nobody has written yet, or text
          silently passed off as translated. */}
      {data.page.fallback && (
        <p
          lang={data.page.language || undefined}
          className="mb-5 rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2 text-sm text-[var(--muted)]"
        >
          <Languages className="mr-1.5 inline h-3.5 w-3.5 align-[-2px]" aria-hidden="true" />
          {t("page.notTranslatedPrefix")}
          {languageName(data.page.language, lang)}
          {t("page.notTranslatedSuffix")}
        </p>
      )}
      {showToc && <TableOfContents headings={headings} variant="inline" />}
      {/* versionDir is the page file's own directory name, not the URL
          segment: `../assets/x.png` in the source resolves against
          content/<project>/<version>/<category>/, and "" (an unversioned
          project) makes that exactly the path it always was. */}
      {/* lang only when the text is NOT in the language being read: the
          notice above already says so in words, and this is the same
          statement in the markup, for the readers who need it said there --
          a screen reader switches voice on it, and a browser stops offering
          to translate a page that is already in the reader's language. */}
      {comparing && data.versions ? (
        <VersionChanges
          page={data.page}
          projectSlug={data.project.slug}
          categorySlug={data.category.slug}
          versions={data.versions}
          other={compared}
          lang={data.page.language || lang}
        />
      ) : (
        <MarkdownView
          content={data.page.markdown_content}
          title={data.page.title}
          projectSlug={data.project.slug}
          categorySlug={data.category.slug}
          versionDir={data.page.version}
          lang={data.page.fallback ? data.page.language || undefined : undefined}
          glossary={glossary}
          imageSizes={data.image_sizes}
        />
      )}
      <PrintLinks />
      <div className="reader-chrome mt-10">
        <DoneButton path={pathname} />
      </div>
      <PageFeedback
        project={data.project.slug}
        page={data.page.slug}
        language={data.page.language}
        version={data.page.version}
      />
      {/* Told when this page changes. Only on the version a reader lands on,
          and never for a private project: feed readers never sign in. */}
      {!version && !data.project.private && (
        <div className="reader-chrome mt-2">
          <FeedLink
            path={`/p/${encodeURIComponent(data.project.slug)}/pages/${encodeURIComponent(data.page.slug)}`}
          />
        </div>
      )}
      <RelatedPages project={data.project.slug} page={data.page.slug} version={version} />
      <PageFooterNav nav={nav} pageSlug={data.page.slug} lang={lang} version={version} />
      {/* Screen-invisible; the address and date a printout would otherwise
          not carry. Last in the flow so it lands at the foot of the text. */}
      <PrintMargins
        pdf={site.pdf}
        values={{
          project: data.project.name,
          version: data.versions
            ? (data.versions.frozen.find((v) => v.id === data.versions!.selected)?.label ?? data.versions.current_label)
            : "",
          title: data.page.title,
          date: formatIsoDate(new Date().toISOString().slice(0, 10), uiLang),
          site: siteText(site, "name", lang),
        }}
      />
      <PrintSource updated={data.last_updated ? formatIsoDate(data.last_updated, uiLang) : undefined} />
    </DocsShell>
  );
}
