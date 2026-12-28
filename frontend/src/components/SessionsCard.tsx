import { useEffect, useState } from "react";
import { toast } from "sonner";
import { MonitorSmartphone } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api, ApiError, type OwnSession } from "@/lib/api";
import { deviceName } from "@/lib/device";
import { useI18n } from "@/lib/i18n";
import { relativeTime } from "@/lib/time";

/** Where this account is signed in, and the way to end it from here: the
 *  laptop that was left somewhere, the browser of a colleague. */
export function SessionsCard() {
  const { t, lang } = useI18n();
  const [sessions, setSessions] = useState<OwnSession[] | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api
      .ownSessions()
      .then((r) => setSessions(r.sessions))
      .catch(() => setSessions(null));
  }, []);

  async function end(id: string) {
    setBusy(true);
    try {
      const { sessions: left } = await api.endOwnSession(id);
      setSessions(left);
      toast.success(t("sessions.ended"));
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : t("common.error"));
    } finally {
      setBusy(false);
    }
  }

  if (!sessions) return null;
  return (
    <Card className="mb-4">
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
        <CardTitle className="text-base font-semibold text-[var(--ink)]">{t("sessions.title")}</CardTitle>
        {sessions.length > 1 && (
          <Button size="sm" variant="outline" disabled={busy} onClick={() => void end("others")}>
            {t("sessions.endOthers")}
          </Button>
        )}
      </CardHeader>
      <CardContent>
        <ul className="divide-y divide-[var(--border)] rounded-lg border border-[var(--border)]">
          {sessions.map((session) => {
            const device = deviceName(session.user_agent) || t("sessions.unknown");
            return (
              <li key={session.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2.5 text-sm">
                <MonitorSmartphone className="h-4 w-4 shrink-0 text-[var(--muted)]" aria-hidden="true" />
                <span className="min-w-0 flex-1 basis-48">
                  <span className="font-medium" title={session.user_agent}>
                    {device}
                  </span>
                  <span className="block text-[var(--muted)]">
                    {session.current
                      ? t("sessions.current")
                      : t("sessions.seen").replace("{when}", relativeTime(session.last_seen_at, lang))}
                    {session.address && ` · ${session.address}`}
                  </span>
                </span>
                {!session.current && (
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={busy}
                    aria-label={t("sessions.endOne").replace("{device}", device)}
                    onClick={() => void end(session.id)}
                  >
                    {t("sessions.end")}
                  </Button>
                )}
              </li>
            );
          })}
        </ul>
      </CardContent>
    </Card>
  );
}
