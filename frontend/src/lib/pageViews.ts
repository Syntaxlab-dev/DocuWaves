import { useEffect } from "react";
import { api } from "@/lib/api";
import { useSite } from "@/lib/site";

/** Tells the server that a page was opened, where the operator counts that
 *  (PAGE_VIEWS, backend services/page_views.py). The page's name and nothing
 *  about the reader; not at all from a browser that asks not to be tracked. */
export function useCountedView(project: string | undefined, page: string | undefined, language: string): void {
  const { site } = useSite();
  const on = Boolean(site.page_views);
  useEffect(() => {
    if (!on || !project || !page) return;
    const wish = navigator as Navigator & { globalPrivacyControl?: boolean };
    if (wish.doNotTrack === "1" || wish.globalPrivacyControl) return;
    api.publicPageView(project, page, language).catch(() => {});
  }, [on, project, page, language]);
}
