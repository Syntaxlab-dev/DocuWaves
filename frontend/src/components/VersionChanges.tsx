import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { X } from "lucide-react";
import { MarkdownView } from "@/components/MarkdownView";
import { comparableVersions } from "@/components/PageMenu";
import { SkeletonLines } from "@/components/Skeleton";
import { ApiError, api, type Page, type VersionInfo } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { blockDiff, wordDiff, type BlockChange } from "@/lib/textDiff";

/**
 * What changed on this page between two versions, as `?compare=<version>` on
 * the page's own address. Always told forwards, from the older version to the
 * newer one, whichever of the two is being read.
 */
export function VersionChanges({
  page,
  projectSlug,
  categorySlug,
  versions,
  other,
  lang,
}: {
  page: Page;
  projectSlug: string;
  categorySlug: string;
  versions: VersionInfo;
  other: string;
  lang: string;
}) {
  const { t } = useI18n();
  const navigate = useNavigate();
  const [found, setFound] = useState<{ id: string; page: Page | null } | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let alive = true;
    setFailed(false);
    api
      .publicGetPage(projectSlug, page.slug, lang, other)
      .then((result) => alive && setFound({ id: other, page: result.page }))
      .catch((error) => {
        if (!alive) return;
        if (error instanceof ApiError && error.status === 404) setFound({ id: other, page: null });
        else setFailed(true);
      });
    return () => {
      alive = false;
    };
  }, [projectSlug, page.slug, lang, other]);

  // Newest first, as the version list is.
  const order = [versions.current_id, ...versions.frozen.map((v) => v.id)];
  const name = (id: string) =>
    id === versions.current_id ? versions.current_label : (versions.frozen.find((v) => v.id === id)?.label ?? id);
  const otherIsOlder = order.indexOf(other) > order.indexOf(versions.selected);
  const [from, to] = otherIsOlder ? [other, versions.selected] : [versions.selected, other];
  const theirs = found?.id === other ? found.page : undefined;
  const changes = useMemo(() => {
    if (!theirs) return null;
    const texts = [theirs.markdown_content, page.markdown_content];
    if (!otherIsOlder) texts.reverse();
    return blockDiff(texts[0], texts[1]);
  }, [theirs, page.markdown_content, otherIsOlder]);
  const count = changes?.filter((c) => c.kind !== "same").length ?? 0;

  const view = (markdown: string) => (
    <MarkdownView content={markdown} projectSlug={projectSlug} categorySlug={categorySlug} versionDir={page.version} />
  );

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-xl border border-[var(--border)] bg-[var(--surface)] px-4 py-3 text-sm">
        <span className="font-semibold">
          {t("changes.between").replace("{from}", name(from)).replace("{to}", name(to))}
        </span>
        <label className="flex items-center gap-2 text-[var(--muted)]">
          {t("changes.with")}
          <select
            value={other}
            onChange={(e) => navigate(`?compare=${encodeURIComponent(e.target.value)}`, { replace: true })}
            className="h-8 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2 text-[var(--ink)]"
          >
            {comparableVersions(versions).map((id) => (
              <option key={id} value={id}>
                {name(id)}
              </option>
            ))}
          </select>
        </label>
        <button
          type="button"
          onClick={() => navigate(window.location.pathname, { replace: true })}
          className="ml-auto flex items-center gap-1.5 rounded-lg px-2 py-1 text-[var(--muted)] hover:bg-[var(--surface-2)] hover:text-[var(--ink)]"
        >
          <X className="h-4 w-4" aria-hidden="true" />
          {t("changes.close")}
        </button>
      </div>
      {failed ? (
        <p className="text-[var(--muted)]">{t("common.error")}</p>
      ) : theirs === undefined ? (
        <SkeletonLines rows={6} label={t("common.loading")} />
      ) : theirs === null ? (
        <p className="text-[var(--muted)]">{t("changes.missing").replace("{version}", name(other))}</p>
      ) : (
        <>
          <p role="status" className="mb-4 text-sm text-[var(--muted)]">
            {count ? t("changes.count").replace("{n}", String(count)) : t("changes.none")}
          </p>
          {count > 0 && changes?.map((change, i) => <ChangedBlock key={i} change={change} view={view} />)}
        </>
      )}
    </div>
  );
}

function ChangedBlock({ change, view }: { change: BlockChange; view: (markdown: string) => React.ReactNode }) {
  const { t } = useI18n();
  if (change.kind === "same") {
    return (
      <details className="my-3 rounded-lg border border-dashed border-[var(--border)] px-4 py-2 text-sm text-[var(--muted)]">
        <summary className="cursor-pointer">{t("changes.same").replace("{n}", String(change.blocks.length))}</summary>
        <div className="mt-3 text-[var(--ink)]">{view(change.blocks.join("\n\n"))}</div>
      </details>
    );
  }
  if (change.kind === "changed") {
    return (
      <div className="version-change is-changed">
        <span className="version-change-kind">{t("changes.changed")}</span>
        {/* The Markdown as written, so a new link target or code option shows
            as well and not only what it looks like. */}
        <p className="font-mono text-sm break-words whitespace-pre-wrap">
          {wordDiff(change.before, change.after).map((part, i) =>
            part.kind === "added" ? <ins key={i}>{part.value}</ins> : part.kind === "removed" ? <del key={i}>{part.value}</del> : part.value,
          )}
        </p>
      </div>
    );
  }
  return (
    <div className={`version-change is-${change.kind}`}>
      <span className="version-change-kind">{t(change.kind === "added" ? "changes.added" : "changes.removed")}</span>
      {view(change.block)}
    </div>
  );
}
