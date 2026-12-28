import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { fromLines, toLines } from "@/lib/redirectLines";

/**
 * Old addresses of whatever the documentation lived in before, and where
 * they lead now (backend services/site_redirects.py). Sits with the import,
 * because that is the day somebody needs it.
 */
export function RedirectsCard() {
  const { t } = useI18n();
  const [text, setText] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api
      .adminGetRedirects()
      .then((r) => setText(toLines(r.redirects)))
      .catch(() => setText(null));
  }, []);

  if (text === null) return null;

  async function save() {
    const { redirects, badLine } = fromLines(text ?? "");
    if (badLine !== null) {
      toast.error(t("redirects.badLine").replace("{line}", String(badLine)));
      return;
    }
    setBusy(true);
    try {
      const r = await api.adminSetRedirects(redirects);
      setText(toLines(r.redirects));
      toast.success(t("redirects.saved"));
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : t("common.error"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card className="mb-4">
      <CardHeader>
        <CardTitle className="text-base font-semibold text-[var(--ink)]">{t("redirects.title")}</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <p className="text-sm text-[var(--muted)]">{t("redirects.intro")}</p>
        <Textarea
          rows={5}
          value={text}
          spellCheck={false}
          aria-label={t("redirects.title")}
          placeholder={"/docs/install.html /p/guide/pages/installation\n/wiki/* /p/wiki/pages/*"}
          className="font-mono"
          onChange={(e) => setText(e.target.value)}
        />
        <Button size="sm" disabled={busy} onClick={() => void save()}>
          {t("redirects.save")}
        </Button>
      </CardContent>
    </Card>
  );
}
