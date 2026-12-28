import type { ReactNode } from "react";
import type { ProjectNav } from "@/lib/api";
import { DocsSidebar } from "@/components/DocsSidebar";
import { OldVersionNotice } from "@/components/OldVersionNotice";
import { SkeletonLines } from "@/components/Skeleton";
import { useI18n } from "@/lib/i18n";

/**
 * The three reading views (project, category, page) all sit in the same
 * frame: the contents on a rail along the left edge, the text in the middle,
 * and optionally "on this page" to its right. The home page deliberately
 * isn't one of them -- it's the entry point, where project tiles are the
 * navigation and there is no project to show a tree for yet.
 *
 * `nav` is null while the tree is loading for the first time, and `loading`
 * is set while only the text is: the frame is drawn either way, so moving
 * from page to page changes the text and nothing else.
 */
export function DocsShell({
  nav,
  activeCategorySlug,
  activePageSlug,
  aside,
  wide = false,
  loading = false,
  children,
}: {
  nav: ProjectNav | null;
  activeCategorySlug?: string;
  activePageSlug?: string;
  aside?: ReactNode;
  /** Tiles rather than text: use the room a text column would leave. */
  wide?: boolean;
  loading?: boolean;
  children?: ReactNode;
}) {
  const { t } = useI18n();
  return (
    <div className="docs-shell lg:grid lg:grid-cols-[18rem_minmax(0,1fr)]">
      <div className="docs-rail">
        {nav && <DocsSidebar nav={nav} activeCategorySlug={activeCategorySlug} activePageSlug={activePageSlug} />}
      </div>
      <div className="flex min-w-0 justify-center gap-12 px-4 pt-6 pb-20 sm:px-8 lg:pt-10 xl:px-12">
        {/* min-w-0: without it a wide code block or table inside the
            Markdown stretches this flex item instead of scrolling in place,
            and pushes the columns off the screen. */}
        <div className={`min-w-0 flex-1 ${wide ? "max-w-5xl" : "max-w-[48rem]"}`}>
          {/* One place for the "this is an old version" notice rather than
              one per view: all three reading views sit in this frame, and a
              reader on a frozen version has to see it on every one of them,
              not only on a page. It renders nothing anywhere else. */}
          <OldVersionNotice />
          {loading || !nav ? (
            <SkeletonLines rows={6} label={t("common.loading")} />
          ) : (
            // Keyed, so each page's text settles in (see .view-enter) while
            // the frame around it stays mounted.
            <div key={`${activeCategorySlug}/${activePageSlug}`} className="view-enter">
              {children}
            </div>
          )}
        </div>
        {aside}
      </div>
    </div>
  );
}
