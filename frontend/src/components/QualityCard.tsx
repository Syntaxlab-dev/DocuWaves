import { useCallback, useEffect, useState } from "react";
import { ChevronRight, CircleAlert, Lightbulb, TriangleAlert } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";
import { WritingRules } from "@/components/WritingRules";
import { api, ApiError, type QualityCheckCode, type QualityFinding, type QualityReport, type QualitySummary } from "@/lib/api";
import { usePermissions } from "@/lib/auth";
import { formatIsoDate } from "@/lib/dates";
import { useI18n } from "@/lib/i18n";

/** Shown at once under a check; the rest on request. */
const SHOWN = 25;
/** The findings whose detail is a link target with a better one on offer. */
const FIXABLE: QualityCheckCode[] = ["broken_link", "moved_link"];

/** The checks whose detail is a bare number or code. */
const SENTENCE: Partial<Record<QualityCheckCode, Parameters<ReturnType<typeof useI18n>["t"]>[0]>> = {
  long_page: "quality.detail.long_page",
  thin_page: "quality.detail.thin_page",
  hard_to_read: "quality.detail.hard_to_read",
  outdated_translation: "quality.detail.outdated_translation",
  missing_translation: "quality.detail.missing_translation",
};

const SEVERITY = {
  error: { icon: CircleAlert, color: "text-[var(--danger)]" },
  warning: { icon: TriangleAlert, color: "text-[var(--warning)]" },
  hint: { icon: Lightbulb, color: "text-[var(--muted)]" },
} as const;

type Check = QualityReport["checks"][number];
type OpenPage = (page: { project_slug: string; category_id: number; slug: string; language: string }) => void;

/**
 * What could be better about a project's texts (backend services/quality.py):
 * one number, and below it the findings, folded up by kind so that twenty
 * kinds of check never look like twenty problems.
 */
export function QualityCard({ onOpenPage }: { onOpenPage: OpenPage }) {
  const { t } = useI18n();
  const [projects, setProjects] = useState<({ slug: string; name: string } & QualitySummary)[] | null>(null);
  const [slug, setSlug] = useState("");
  const [report, setReport] = useState<QualityReport | null>(null);

  const load = useCallback(
    (project: string) =>
      api
        .adminQuality(project)
        .then(setReport)
        .catch((err) => toast.error(err instanceof ApiError ? err.message : t("common.error"))),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [],
  );

  useEffect(() => {
    api
      .adminQualityOverview()
      .then((r) => {
        setProjects(r.projects);
        // The one that needs it most.
        const worst = [...r.projects].filter((p) => p.pages > 0).sort((a, b) => a.score - b.score)[0] ?? r.projects[0];
        if (worst) setSlug(worst.slug);
      })
      .catch(() => setProjects([]));
  }, []);

  useEffect(() => {
    setReport(null);
    if (slug) void load(slug);
  }, [slug, load]);

  return (
    <>
      <PageHeader title={t("quality.title")} description={t("quality.intro")}>
        {projects && projects.length > 1 && (
          <select
            aria-label={t("quality.project")}
            value={slug}
            onChange={(e) => setSlug(e.target.value)}
            className="h-9 max-w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 text-sm"
          >
            {projects.map((p) => (
              <option key={p.slug} value={p.slug}>
                {p.pages > 0 ? `${p.name} (${p.score})` : p.name}
              </option>
            ))}
          </select>
        )}
      </PageHeader>
      {(projects === null || (slug && !report)) && <p className="text-sm text-[var(--muted)]">{t("common.loading")}</p>}
      {report && (
        <>
          <Score report={report} />
          {report.checks.length === 0 && report.pages > 0 && (
            <p className="mb-4 text-sm text-[var(--muted)]">{t("quality.none")}</p>
          )}
          <div className="mb-4 flex flex-col gap-2">
            {report.checks.map((check) => (
              <CheckSection
                key={`${report.project_slug}/${check.code}`}
                check={check}
                project={report.project_slug}
                onOpenPage={onOpenPage}
                onFixed={() => void load(report.project_slug)}
              />
            ))}
          </div>
          <ExternalLinks report={report} />
        </>
      )}
      <WritingRules onSaved={() => slug && void load(slug)} />
    </>
  );
}

function Score({ report }: { report: QualityReport }) {
  const { t } = useI18n();
  if (report.pages === 0 && report.checks.length === 0)
    return <p className="mb-4 text-sm text-[var(--muted)]">{t("quality.empty")}</p>;
  return (
    <Card className="mb-4">
      <CardContent className="flex flex-wrap items-center gap-x-10 gap-y-4 pt-5">
        <div>
          <div className="text-sm font-medium">{t("quality.score")}</div>
          <div>
            <span className="text-4xl font-bold">{report.score}</span>{" "}
            <span className="text-sm text-[var(--muted)]">{t("quality.of100")}</span>
          </div>
        </div>
        <div className="min-w-0 flex-1 basis-64 text-sm">
          <p>
            {t("quality.counts")
              .replace("{pages}", String(report.pages))
              .replace("{errors}", String(report.errors))
              .replace("{warnings}", String(report.warnings))}
          </p>
          <p className="mt-1 text-[var(--muted)]">{t("quality.scoreHint")}</p>
        </div>
        {report.history.length > 1 && <Trend history={report.history} />}
      </CardContent>
    </Card>
  );
}

const WIDTH = 220;
const HEIGHT = 56;

/** The score day by day, on the full scale from 0 to 100: a fall from 98 to
 *  96 must not look like a collapse. */
function Trend({ history }: { history: QualityReport["history"] }) {
  const { t, lang } = useI18n();
  const days = history.slice(-90);
  const x = (i: number) => 4 + (i / (days.length - 1)) * (WIDTH - 8);
  const y = (score: number) => 4 + (1 - score / 100) * (HEIGHT - 8);
  const since = t("quality.trend").replace("{day}", formatIsoDate(days[0].day, lang));
  const step = (WIDTH - 8) / (days.length - 1);
  return (
    <figure className="text-xs text-[var(--muted)]">
      <svg
        width={WIDTH}
        height={HEIGHT}
        role="img"
        aria-label={`${since}: ${days[0].score} → ${days[days.length - 1].score}`}
      >
        <line x1={0} x2={WIDTH} y1={HEIGHT - 4} y2={HEIGHT - 4} stroke="var(--border)" />
        <polyline
          points={days.map((d, i) => `${x(i)},${y(d.score)}`).join(" ")}
          fill="none"
          stroke="var(--accent)"
          strokeWidth={2}
          strokeLinejoin="round"
          strokeLinecap="round"
        />
        <circle cx={x(days.length - 1)} cy={y(days[days.length - 1].score)} r={4} fill="var(--accent)" />
        {days.map((d, i) => (
          <rect key={d.day} x={x(i) - step / 2} y={0} width={step} height={HEIGHT} fill="transparent">
            <title>{`${formatIsoDate(d.day, lang)}: ${d.score}`}</title>
          </rect>
        ))}
      </svg>
      <figcaption>{since}</figcaption>
    </figure>
  );
}

function CheckSection({
  check,
  project,
  onOpenPage,
  onFixed,
}: {
  check: Check;
  project: string;
  onOpenPage: OpenPage;
  onFixed: () => void;
}) {
  const { t } = useI18n();
  const { canWriteProject } = usePermissions();
  const [all, setAll] = useState(false);
  const { icon: Icon, color } = SEVERITY[check.severity];
  const shown = all ? check.findings : check.findings.slice(0, SHOWN);

  async function fix(finding: QualityFinding) {
    if (finding.page_id === null) return;
    try {
      await api.adminFixLink(finding.page_id, finding.detail, finding.suggestion);
      toast.success(t("quality.applied"));
      onFixed();
    } catch (err) {
      const fromSnippet = err instanceof ApiError && err.message === "not_in_page";
      toast.error(fromSnippet ? t("quality.applySnippet") : err instanceof ApiError ? err.message : t("common.error"));
    }
  }

  function detail(finding: QualityFinding): string {
    const sentence = SENTENCE[check.code];
    return sentence ? t(sentence).replace("{x}", finding.detail) : finding.detail;
  }

  return (
    <details className="group rounded-xl border border-[var(--border)] bg-[var(--surface)]" open={check.severity === "error"}>
      <summary className="flex cursor-pointer list-none items-center gap-3 px-4 py-3">
        <Icon className={`h-4 w-4 shrink-0 ${color}`} aria-hidden="true" />
        <span className="sr-only">{t(`quality.${check.severity}`)}:</span>
        <span className="min-w-0 flex-1 font-medium">{t(`quality.check.${check.code}`)}</span>
        <span className="tabular-nums text-sm text-[var(--muted)]">{check.findings.length}</span>
        <ChevronRight className="h-4 w-4 shrink-0 text-[var(--muted)] transition-transform group-open:rotate-90" aria-hidden="true" />
      </summary>
      <div className="border-t border-[var(--border)] px-4 py-3">
        <p className="mb-2 text-sm text-[var(--muted)]">{t(`quality.why.${check.code}`)}</p>
        <ul className="divide-y divide-[var(--border)] text-sm">
          {shown.map((f, index) => (
            <li key={index} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2">
              <div className="min-w-0 flex-1 basis-60">
                {f.page_id !== null && f.category_id !== null && (
                  <button
                    type="button"
                    className="max-w-full truncate text-left font-medium hover:underline"
                    onClick={() =>
                      onOpenPage({ project_slug: project, category_id: f.category_id!, slug: f.slug, language: f.language })
                    }
                  >
                    {f.title}
                    {f.language && <span className="font-normal text-[var(--muted)]"> · {f.language.toUpperCase()}</span>}
                  </button>
                )}
                <div className="break-words text-[var(--muted)]">
                  {f.line > 0 && `${t("quality.line").replace("{n}", String(f.line))}${f.detail ? ": " : ""}`}
                  {f.line === 0 && FIXABLE.includes(check.code) && `${t("quality.fromSnippet")}: `}
                  {detail(f)}
                </div>
                {(f.suggestion || check.code === "wording") && (
                  <div className="break-words">
                    {t("quality.instead")} {f.suggestion || t("quality.leaveOut")}
                  </div>
                )}
              </div>
              {f.suggestion && f.line > 0 && FIXABLE.includes(check.code) && canWriteProject(project) && (
                <Button size="sm" variant="outline" onClick={() => void fix(f)}>
                  {t("quality.apply")}
                </Button>
              )}
            </li>
          ))}
        </ul>
        {shown.length < check.findings.length && (
          <Button size="sm" variant="ghost" onClick={() => setAll(true)}>
            {t("quality.all").replace("{n}", String(check.findings.length))}
          </Button>
        )}
      </div>
    </details>
  );
}

function ExternalLinks({ report }: { report: QualityReport }) {
  const { t } = useI18n();
  const links = report.external_links;
  if (links.length === 0) return null;
  async function copy() {
    try {
      await navigator.clipboard.writeText(links.map((l) => l.url).join("\n"));
      toast.success(t("quality.copied"));
    } catch {
      toast.error(t("common.error"));
    }
  }
  return (
    <details className="group mb-4 rounded-xl border border-[var(--border)] bg-[var(--surface)]">
      <summary className="flex cursor-pointer list-none items-center gap-3 px-4 py-3">
        <span className="min-w-0 flex-1 font-medium">{t("quality.external")}</span>
        <span className="tabular-nums text-sm text-[var(--muted)]">{links.length}</span>
        <ChevronRight className="h-4 w-4 shrink-0 text-[var(--muted)] transition-transform group-open:rotate-90" aria-hidden="true" />
      </summary>
      <div className="border-t border-[var(--border)] px-4 py-3">
        <div className="mb-2 flex flex-wrap items-start justify-between gap-3">
          <p className="min-w-0 flex-1 basis-60 text-sm text-[var(--muted)]">{t("quality.externalHint")}</p>
          <Button size="sm" variant="outline" onClick={() => void copy()}>
            {t("quality.copyLinks")}
          </Button>
        </div>
        <ul className="max-h-96 divide-y divide-[var(--border)] overflow-y-auto text-sm" tabIndex={0}>
          {links.map((link) => (
            <li key={link.url} className="py-1.5">
              <a href={link.url} target="_blank" rel="noreferrer" className="break-all hover:underline">
                {link.url}
              </a>
              <span className="text-[var(--muted)]"> · {[...new Set(link.pages.map((p) => p.title))].join(", ")}</span>
            </li>
          ))}
        </ul>
      </div>
    </details>
  );
}
