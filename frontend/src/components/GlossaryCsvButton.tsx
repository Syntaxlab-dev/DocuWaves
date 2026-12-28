import { useRef } from "react";
import { toast } from "sonner";
import { Upload } from "lucide-react";
import { Button } from "@/components/ui/button";
import { addGlossaryCsv } from "@/lib/glossaryCsv";
import { useI18n } from "@/lib/i18n";

/** Terms from a spreadsheet into the glossary's text field. Nothing is saved
 *  yet: what came in can be read over first. */
export function GlossaryCsvButton({ glossary, onChange }: { glossary: string; onChange: (text: string) => void }) {
  const { t } = useI18n();
  const picker = useRef<HTMLInputElement>(null);

  async function read(file: File) {
    const bytes = await file.arrayBuffer();
    let csv: string;
    try {
      csv = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
    } catch {
      // Excel on Windows still writes its own old encoding.
      csv = new TextDecoder("windows-1252").decode(bytes);
    }
    const { text, added, known } = addGlossaryCsv(glossary, csv);
    if (added) onChange(text);
    const message = t("glossaryCsv.done").replace("{n}", String(added)).replace("{known}", String(known));
    if (added) toast.success(message);
    else toast.info(message);
  }

  return (
    <>
      <Button size="sm" variant="outline" title={t("glossaryCsv.hint")} onClick={() => picker.current?.click()}>
        <Upload className="h-3.5 w-3.5" />
        {t("glossaryCsv.button")}
      </Button>
      <input
        ref={picker}
        type="file"
        accept=".csv,.tsv,.txt,text/csv"
        className="hidden"
        aria-label={t("glossaryCsv.button")}
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = "";
          if (file) void read(file);
        }}
      />
    </>
  );
}
