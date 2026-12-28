import { useState } from "react";
import { CopyButton } from "@/components/CopyButton";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { embedCode } from "@/lib/embed";
import { useI18n } from "@/lib/i18n";

/** The tag that shows this page inside another site, ready to paste. */
export function EmbedDialog({ address, title, onClose }: { address: string; title: string; onClose: () => void }) {
  const { t } = useI18n();
  const [height, setHeight] = useState("600");
  const code = embedCode(address, title, Math.min(5000, Math.max(200, Number.parseInt(height, 10) || 600)));
  return (
    <Dialog title={t("embed.title")} description={t("embed.hint")} onClose={onClose}>
      <label className="flex items-center gap-2 text-sm">
        {t("embed.height")}
        <Input type="number" min={200} max={5000} step={50} value={height} onChange={(e) => setHeight(e.target.value)} className="h-9 w-28" />
      </label>
      <div className="code-block mt-3">
        <code className="block rounded-lg border border-[var(--border)] bg-[var(--surface-2)] p-3 pr-12 text-xs break-all">{code}</code>
        <CopyButton getText={() => code} />
      </div>
    </Dialog>
  );
}
