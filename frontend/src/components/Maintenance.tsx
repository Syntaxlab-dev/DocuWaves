import { useState } from "react";
import { toast } from "sonner";
import { Construction } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, ApiError } from "@/lib/api";
import { useAuth, usePermissions } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import { relativeTime } from "@/lib/time";

function useSwitch() {
  const { t } = useI18n();
  const { refresh } = useAuth();
  const [busy, setBusy] = useState(false);
  async function change(on: boolean, note = "") {
    setBusy(true);
    try {
      await api.adminMaintenance(on, note);
      await refresh();
      toast.success(t(on ? "maintenance.switchedOn" : "maintenance.switchedOff"));
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : t("common.error"));
    } finally {
      setBusy(false);
    }
  }
  return { busy, change };
}

/** Over every admin view while nothing can be changed (backend
 *  services/maintenance.py): said before somebody writes, not after. */
export function MaintenanceNotice() {
  const { t, lang } = useI18n();
  const { status } = useAuth();
  const { isAdmin } = usePermissions();
  const { busy, change } = useSwitch();
  const state = status?.maintenance;
  if (!state?.on) return null;
  return (
    <div
      role="status"
      className="mb-4 flex flex-wrap items-center gap-3 rounded-lg border border-[color-mix(in_srgb,var(--warning)_40%,transparent)] bg-[var(--warning-soft)] px-3 py-2 text-sm"
    >
      <Construction className="h-4 w-4 shrink-0 text-[var(--warning)]" aria-hidden="true" />
      <p className="min-w-0 flex-1 basis-56">
        <strong className="font-medium">{t("maintenance.banner")}</strong> {state.note}{" "}
        <span className="text-[var(--muted)]">
          {t("maintenance.since").replace("{who}", state.by || "—").replace("{when}", relativeTime(state.since, lang))}
        </span>
      </p>
      {isAdmin && (
        <Button size="sm" variant="outline" disabled={busy} onClick={() => void change(false)}>
          {t("maintenance.end")}
        </Button>
      )}
    </div>
  );
}

/** The switch, on the diagnostics page. Gone while it is on: the notice
 *  above has the way back. */
export function MaintenanceSwitch() {
  const { t } = useI18n();
  const { status } = useAuth();
  const { busy, change } = useSwitch();
  const [note, setNote] = useState("");
  if (status?.maintenance?.on) return null;
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        void change(true, note.trim());
      }}
      className="rounded-lg border border-[var(--border)] px-3 py-2"
    >
      <div className="text-sm font-medium">{t("maintenance.title")}</div>
      <p className="mt-0.5 text-xs text-[var(--muted)]">{t("maintenance.hint")}</p>
      <div className="mt-2 flex flex-wrap gap-2">
        <Input
          value={note}
          onChange={(e) => setNote(e.target.value)}
          maxLength={200}
          aria-label={t("maintenance.note")}
          placeholder={t("maintenance.note")}
          className="h-8 min-w-0 flex-1 basis-56"
        />
        <Button type="submit" size="sm" variant="outline" disabled={busy}>
          {t("maintenance.start")}
        </Button>
      </div>
    </form>
  );
}
