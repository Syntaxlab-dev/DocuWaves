import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { CircleCheck, CircleX, Clock, Send } from "lucide-react";
import { SkeletonLines } from "@/components/Skeleton";
import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/ui/page-header";
import { api, ApiError, type Webhooks } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { relativeTime } from "@/lib/time";

const STATE = {
  ok: { Icon: CircleCheck, color: "text-[var(--success)]" },
  waiting: { Icon: Clock, color: "text-[var(--warning)]" },
  failed: { Icon: CircleX, color: "text-[var(--danger)]" },
} as const;

/** Where changes are announced, a test for each address, and what became of
 *  the last messages. The addresses themselves are set in the environment
 *  (WEBHOOK_URLS): they are secrets, and this page never sees them. */
export function WebhooksCard() {
  const { t, lang } = useI18n();
  const [data, setData] = useState<Webhooks | null>(null);
  const [failed, setFailed] = useState(false);
  const [testing, setTesting] = useState<number | null>(null);

  const load = useCallback(() => api.adminWebhooks().then(setData).catch(() => setFailed(true)), []);
  useEffect(() => {
    void load();
  }, [load]);

  /** An event this frontend has a word for, or its own name. */
  const event = (name: string) => {
    const key = `webhooks.event.${name}`;
    const text = t(key as never);
    return text === key ? name : text;
  };

  async function test(index: number) {
    setTesting(index);
    try {
      const { ok, answer } = await api.adminTestWebhook(index);
      if (ok) toast.success(t("webhooks.testOk"));
      else toast.error(t("webhooks.testFailed").replace("{answer}", answer));
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : t("common.error"));
    } finally {
      setTesting(null);
    }
  }

  const box = "divide-y divide-[var(--border)] overflow-hidden rounded-2xl border border-[var(--border)] bg-[var(--surface)]";
  return (
    <>
      <PageHeader title={t("webhooks.title")} description={t("webhooks.intro")} />
      {failed ? (
        <p className="text-[var(--muted)]">{t("common.error")}</p>
      ) : data === null ? (
        <SkeletonLines rows={4} label={t("common.loading")} />
      ) : (
        <>
          {data.targets.length === 0 && (
            <p className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] px-6 py-10 text-center text-[var(--muted)]">
              {t("webhooks.none")}
            </p>
          )}
          {data.targets.length > 0 && (
            <ul className={box}>
              {data.targets.map((target, index) => (
                <li key={index} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-5 py-3">
                  <div className="min-w-0 flex-1 basis-56">
                    <p className="truncate font-medium">{target.host}</p>
                    <p className="text-sm text-[var(--muted)]">
                      {target.events.map(event).join(", ")}
                      {" · "}
                      {target.projects.length ? target.projects.join(", ") : t("webhooks.allProjects")}
                    </p>
                  </div>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={testing !== null}
                    aria-label={t("webhooks.testOne").replace("{host}", target.host)}
                    onClick={() => void test(index)}
                  >
                    <Send className="h-3.5 w-3.5" />
                    {t("webhooks.test")}
                  </Button>
                </li>
              ))}
            </ul>
          )}
          {data.deliveries.length > 0 && (
            <section className="mt-8">
              <h2 className="mb-3 text-lg font-semibold tracking-tight">{t("webhooks.history")}</h2>
              <ol className={box}>
                {data.deliveries.map((d) => {
                  const { Icon, color } = STATE[d.state];
                  return (
                    <li key={d.id} className="flex items-start gap-3 px-5 py-3 text-sm">
                      <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${color}`} aria-hidden="true" />
                      <div className="min-w-0 flex-1">
                        <p>
                          <span className="font-medium">{event(d.event)}</span>
                          {d.subject && `: ${d.subject}`}
                        </p>
                        <p className="text-[var(--muted)]">
                          {d.target} · {t(`webhooks.state.${d.state}`)}
                          {d.attempts > 1 && `, ${t("webhooks.attempts").replace("{n}", String(d.attempts))}`}
                          {d.answer && ` · ${d.answer}`}
                        </p>
                      </div>
                      <time dateTime={d.at} className="shrink-0 text-[var(--muted)]">
                        {relativeTime(d.at, lang)}
                      </time>
                    </li>
                  );
                })}
              </ol>
            </section>
          )}
        </>
      )}
    </>
  );
}
