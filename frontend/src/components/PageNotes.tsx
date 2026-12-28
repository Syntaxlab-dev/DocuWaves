import { useEffect, useState } from "react";
import { toast } from "sonner";
import { StickyNote, Trash2 } from "lucide-react";
import { MentionTextarea } from "@/components/MentionTextarea";
import { Button } from "@/components/ui/button";
import { api, ApiError, type PageNote } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { relativeTime } from "@/lib/time";

/** What the authors tell each other about this page (backend
 *  services/page_notes.py). Open when there is something to read, one line
 *  when there is not. */
export function PageNotes({ pageId, readOnly }: { pageId: number; readOnly: boolean }) {
  const { t, lang } = useI18n();
  const [notes, setNotes] = useState<PageNote[]>([]);
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let current = true;
    setNotes([]);
    api
      .adminPageNotes(pageId)
      .then((r) => {
        if (!current) return;
        setNotes(r.notes);
        setOpen(r.notes.length > 0);
      })
      .catch(() => {});
    return () => {
      current = false;
    };
  }, [pageId]);

  async function run(change: () => Promise<{ notes: PageNote[] }>, done?: () => void) {
    setBusy(true);
    try {
      setNotes((await change()).notes);
      done?.();
    } catch (err) {
      const full = err instanceof ApiError && err.message === "too_many";
      toast.error(full ? t("notes.tooMany") : err instanceof ApiError ? err.message : t("common.error"));
    } finally {
      setBusy(false);
    }
  }

  if (readOnly && notes.length === 0) return null;
  return (
    <div className="mt-2 text-sm">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className="inline-flex items-center gap-1.5 text-[var(--muted)] hover:text-[var(--ink)]"
      >
        <StickyNote className="h-4 w-4" />
        {t("notes.title")}
        {notes.length > 0 && <span>({notes.length})</span>}
      </button>
      {open && (
        <div className="mt-2 flex flex-col gap-2 rounded-lg border border-[var(--border)] px-3 py-3">
          {notes.length > 0 && (
            <ul className="flex flex-col gap-3">
              {notes.map((note) => (
                <li key={note.id}>
                  <div className="flex items-center gap-2 text-xs text-[var(--muted)]">
                    <span className="min-w-0 flex-1 truncate">
                      {note.author}, {relativeTime(note.created_at, lang)}
                    </span>
                    {!readOnly && (
                      <button
                        type="button"
                        disabled={busy}
                        aria-label={t("notes.delete")}
                        title={t("notes.delete")}
                        onClick={() => void run(() => api.adminDeleteNote(pageId, note.id))}
                        className="rounded p-1 hover:bg-[var(--surface-2)] hover:text-[var(--danger)]"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                  <p className="break-words whitespace-pre-wrap">{note.text}</p>
                </li>
              ))}
            </ul>
          )}
          {!readOnly && (
            <>
              <MentionTextarea
                rows={2}
                maxLength={2000}
                value={text}
                onValue={setText}
                aria-label={t("notes.new")}
                placeholder={t("notes.placeholder")}
              />
              <Button
                size="sm"
                variant="outline"
                className="self-start"
                disabled={busy || !text.trim()}
                onClick={() => void run(() => api.adminAddNote(pageId, text), () => setText(""))}
              >
                {t("notes.add")}
              </Button>
            </>
          )}
        </div>
      )}
    </div>
  );
}
