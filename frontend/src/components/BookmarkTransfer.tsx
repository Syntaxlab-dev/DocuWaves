import { useRef, useState } from "react";
import { Download, MoreHorizontal, Upload } from "lucide-react";
import { Menu, menuItemClass } from "@/components/ui/menu";
import { useI18n } from "@/lib/i18n";
import { bookmarksFile, importBookmarks, useReaderHistory } from "@/lib/readerHistory";

/** Bookmarks live in one browser. A file takes them to another one. */
export function BookmarkTransfer() {
  const { t } = useI18n();
  const { bookmarks } = useReaderHistory();
  const input = useRef<HTMLInputElement>(null);
  const [note, setNote] = useState("");

  function save() {
    const url = URL.createObjectURL(new Blob([bookmarksFile(bookmarks)], { type: "application/json" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = "docuwaves-bookmarks.json";
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="flex items-center gap-2">
      <span role="status" className="text-xs text-[var(--muted)]">
        {note}
      </span>
      <Menu label={t("bookmarks.menu")} hideLabel variant="ghost" size="icon" align="right" icon={<MoreHorizontal className="h-4 w-4" />}>
        {bookmarks.length > 0 && (
          <button type="button" className={menuItemClass} onClick={save}>
            <Download aria-hidden="true" />
            {t("bookmarks.export")}
          </button>
        )}
        <button type="button" className={menuItemClass} onClick={() => input.current?.click()}>
          <Upload aria-hidden="true" />
          {t("bookmarks.import")}
        </button>
      </Menu>
      <input
        ref={input}
        type="file"
        accept="application/json,.json"
        hidden
        aria-label={t("bookmarks.import")}
        onChange={async (e) => {
          const file = e.target.files?.[0];
          e.target.value = "";
          if (!file) return;
          const added = importBookmarks(await file.text());
          setNote(added === null ? t("bookmarks.unreadable") : t("bookmarks.imported").replace("{n}", String(added)));
        }}
      />
    </div>
  );
}
