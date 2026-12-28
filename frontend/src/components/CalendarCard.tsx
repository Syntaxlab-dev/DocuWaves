import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Copy } from "lucide-react";
import { writeToClipboard } from "@/components/CopyButton";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

/** The address of the account's own calendar (backend
 *  services/calendar_feed.py), to paste into a calendar program. */
export function CalendarCard() {
  const { t } = useI18n();
  const [path, setPath] = useState("");
  useEffect(() => {
    api
      .adminCalendar()
      .then((r) => setPath(r.path))
      .catch(() => {});
  }, []);
  if (!path) return null;
  const address = `${window.location.origin}${path}`;
  return (
    <Card className="mb-4">
      <CardHeader>
        <CardTitle className="text-base font-semibold text-[var(--ink)]">{t("calendar.title")}</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-3 text-sm">
        <p className="text-[var(--muted)]">{t("calendar.intro")}</p>
        <div className="flex items-center gap-2">
          <code className="min-w-0 flex-1 truncate rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2 text-xs">
            {address}
          </code>
          <Button
            size="sm"
            variant="outline"
            onClick={() =>
              void writeToClipboard(address).then((ok) =>
                ok ? toast.success(t("page.copied")) : toast.error(t("page.copyFailed")),
              )
            }
          >
            <Copy className="h-3.5 w-3.5" />
            {t("calendar.copy")}
          </Button>
        </div>
        <p className="text-xs text-[var(--muted)]">{t("calendar.secret")}</p>
      </CardContent>
    </Card>
  );
}
