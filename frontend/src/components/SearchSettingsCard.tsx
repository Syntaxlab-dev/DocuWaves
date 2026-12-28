import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";
import { Textarea } from "@/components/ui/textarea";
import { api, ApiError, type SearchSettings } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { pinsToLines, settingsFromText, synonymsToLines } from "@/lib/searchSettingsText";

/**
 * What the people who write the documentation know and its search does not:
 * words that mean the same, and the page that has to come first (backend
 * services/search_settings.py). Two lists as text, because that is how such
 * a list exists before it gets here.
 */
export function SearchSettingsCard() {
  const { t } = useI18n();
  const [synonyms, setSynonyms] = useState("");
  const [pins, setPins] = useState("");
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);

  function show(settings: SearchSettings) {
    setSynonyms(synonymsToLines(settings.synonyms));
    setPins(pinsToLines(settings.pins));
  }

  useEffect(() => {
    api
      .adminGetSearchSettings()
      .then((settings) => {
        show(settings);
        setReady(true);
      })
      .catch((err) => toast.error(err instanceof ApiError ? err.message : t("common.error")));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function save() {
    const { settings, badLine } = settingsFromText(synonyms, pins);
    if (badLine !== null) {
      toast.error(t("searchSettings.badLine").replace("{line}", String(badLine)));
      return;
    }
    setBusy(true);
    try {
      show(await api.adminSetSearchSettings(settings));
      toast.success(t("searchSettings.saved"));
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : t("common.error"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader title={t("searchSettings.title")} description={t("settings.search")}>
        <Button disabled={!ready || busy} onClick={() => void save()}>
          {t("searchSettings.save")}
        </Button>
      </PageHeader>
      <Card>
        <CardContent className="grid gap-8 pt-5 lg:grid-cols-2">
          <label className="block">
            <span className="block font-semibold">{t("searchSettings.synonyms")}</span>
            <span className="mb-2 mt-1 block text-sm text-[var(--muted)]">{t("searchSettings.synonymsHint")}</span>
            <Textarea
              rows={10}
              value={synonyms}
              disabled={!ready}
              placeholder={t("searchSettings.synonymsExample")}
              onChange={(e) => setSynonyms(e.target.value)}
            />
          </label>
          <label className="block">
            <span className="block font-semibold">{t("searchSettings.pins")}</span>
            <span className="mb-2 mt-1 block text-sm text-[var(--muted)]">{t("searchSettings.pinsHint")}</span>
            <Textarea
              rows={10}
              value={pins}
              disabled={!ready}
              spellCheck={false}
              className="font-mono"
              placeholder="backup = /p/guide/pages/backups"
              onChange={(e) => setPins(e.target.value)}
            />
          </label>
        </CardContent>
      </Card>
    </>
  );
}
