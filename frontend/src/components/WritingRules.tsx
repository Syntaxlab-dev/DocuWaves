import { useEffect, useState } from "react";
import { ChevronRight } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { api, ApiError } from "@/lib/api";
import { usePermissions } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import { rulesFromLines, rulesToLines } from "@/lib/writingRulesText";

/** The words this site avoids (backend services/writing_rules.py), as a list
 *  to paste into. Reported by the quality check above it. */
export function WritingRules({ onSaved }: { onSaved: () => void }) {
  const { t } = useI18n();
  const { canWrite } = usePermissions();
  const [text, setText] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api
      .adminGetWritingRules()
      .then((r) => setText(rulesToLines(r.rules)))
      .catch(() => setText(null));
  }, []);

  if (text === null) return null;

  async function save() {
    const { rules, badLine } = rulesFromLines(text ?? "");
    if (badLine !== null) {
      toast.error(t("quality.rulesBad").replace("{line}", String(badLine)));
      return;
    }
    setBusy(true);
    try {
      setText(rulesToLines((await api.adminSetWritingRules(rules)).rules));
      toast.success(t("quality.rulesSaved"));
      onSaved();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : t("common.error"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <details className="group rounded-xl border border-[var(--border)] bg-[var(--surface)]">
      <summary className="flex cursor-pointer list-none items-center gap-3 px-4 py-3">
        <span className="min-w-0 flex-1 font-medium">{t("quality.rules")}</span>
        <ChevronRight className="h-4 w-4 shrink-0 text-[var(--muted)] transition-transform group-open:rotate-90" aria-hidden="true" />
      </summary>
      <div className="border-t border-[var(--border)] px-4 py-3">
        <label className="block">
          <span className="mb-2 block text-sm text-[var(--muted)]">{t("quality.rulesHint")}</span>
          <Textarea
            rows={8}
            value={text}
            readOnly={!canWrite}
            spellCheck={false}
            aria-label={t("quality.rules")}
            placeholder={t("quality.rulesExample")}
            onChange={(e) => setText(e.target.value)}
          />
        </label>
        {canWrite && (
          <Button className="mt-3" size="sm" disabled={busy} onClick={() => void save()}>
            {t("quality.rulesSave")}
          </Button>
        )}
      </div>
    </details>
  );
}
