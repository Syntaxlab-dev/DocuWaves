import { useState } from "react";
import { Check, Copy } from "lucide-react";
import { writeToClipboard } from "@/components/CopyButton";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { embedCode } from "@/lib/embed";
import { useI18n } from "@/lib/i18n";

/** The tag that shows this page inside another site, ready to paste. */
export function EmbedDialog({ address, title, onClose }: { address: string; title: string; onClose: () => void }) {
  const { t } = useI18n();
  const [height, setHeight] = useState("600");
  const [copied, setCopied] = useState<"" | "yes" | "no">("");
  const code = embedCode(address, title, Math.min(5000, Math.max(200, Number.parseInt(height, 10) || 600)));
  return (
    <Dialog title={t("embed.title")} description={t("embed.hint")} onClose={onClose}>
      <label className="flex items-center gap-2 text-sm">
        {t("embed.height")}
        <Input type="number" min={200} max={5000} step={50} value={height} onChange={(e) => setHeight(e.target.value)} className="h-9 w-28" />
      </label>
      <code className="mt-3 block rounded-lg border border-[var(--border)] bg-[var(--surface-2)] p-3 text-xs break-all">{code}</code>
      <Button className="mt-3" onClick={async () => setCopied((await writeToClipboard(code)) ? "yes" : "no")}>
        {copied === "yes" ? <Check className="h-4 w-4" /> : <Copy className="h-4 w-4" />}
        <span role="status">{t(copied === "yes" ? "page.copied" : copied === "no" ? "page.copyFailed" : "page.copyCode")}</span>
      </Button>
    </Dialog>
  );
}
