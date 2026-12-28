import { useEffect, useRef, useState } from "react";
import { Pause, Play, SkipBack, SkipForward, X } from "lucide-react";
import { useI18n } from "@/lib/i18n";
import { loadVoices, pickVoice, sentences, spokenParts, type SpokenPart } from "@/lib/speech";
import { readStored, writeStored } from "@/lib/theme";

const RATES = [0.8, 1, 1.25, 1.5, 1.75];
const RATE_KEY = "docuwaves-voice-rate";

/**
 * The bar that reads the page aloud, paragraph by paragraph, and marks the
 * one it is at. Mounted means reading.
 *
 * Each paragraph is spoken from its start: pausing cancels and playing says
 * the current one again. The browsers' own pause() loses its place in half of
 * them after a few seconds.
 */
export function ReadAloud({ lang, onClose }: { lang: string; onClose: () => void }) {
  const { t } = useI18n();
  const [parts, setParts] = useState<SpokenPart[]>([]);
  const [voice, setVoice] = useState<SpeechSynthesisVoice | null | undefined>(undefined);
  const [at, setAt] = useState(0);
  const [playing, setPlaying] = useState(true);
  const [rate, setRate] = useState(() => {
    const stored = Number(readStored(RATE_KEY));
    return RATES.includes(stored) ? stored : 1;
  });
  const names = useRef({ code: "", table: "", figure: "" });
  names.current = { code: t("listen.code"), table: t("listen.table"), figure: t("listen.figure") };

  useEffect(() => {
    let alive = true;
    void loadVoices().then((voices) => {
      if (!alive) return;
      const body = document.querySelector<HTMLElement>(".markdown-body");
      const found = body ? spokenParts(body, names.current) : [];
      setParts(found);
      // From where the reader is, not from the top of a page half read.
      const first = found.findIndex(({ element }) => element.getBoundingClientRect().bottom > 120);
      setAt(window.scrollY > 300 && first > 0 ? first : 0);
      setVoice(pickVoice(voices, lang));
    });
    return () => {
      alive = false;
      window.speechSynthesis.cancel();
    };
  }, [lang]);

  const part = parts[at];
  useEffect(() => {
    if (!part) return;
    part.element.classList.add("is-spoken");
    const { top, bottom } = part.element.getBoundingClientRect();
    if (top < 90 || bottom > window.innerHeight - 110) part.element.scrollIntoView({ block: "center", behavior: "smooth" });
    return () => part.element.classList.remove("is-spoken");
  }, [part]);

  useEffect(() => {
    const synth = window.speechSynthesis;
    if (!playing || !voice || !part) return;
    let alive = true;
    const queue = sentences(part.text);
    queue.forEach((text, i) => {
      const words = new SpeechSynthesisUtterance(text);
      words.voice = voice;
      words.lang = voice.lang;
      words.rate = rate;
      if (i === queue.length - 1) {
        words.onend = () => {
          if (!alive) return;
          if (at + 1 < parts.length) setAt(at + 1);
          else onClose();
        };
      }
      words.onerror = (e) => {
        if (alive && e.error !== "interrupted" && e.error !== "canceled") setPlaying(false);
      };
      synth.speak(words);
    });
    return () => {
      alive = false;
      synth.cancel();
    };
  }, [playing, voice, part, parts, at, rate, onClose]);

  const button =
    "grid h-10 w-10 shrink-0 place-items-center rounded-full text-[var(--ink)] hover:bg-[var(--surface-2)] disabled:opacity-40";
  return (
    <div
      role="region"
      aria-label={t("pageMenu.listen")}
      className="reader-chrome pop-in fixed inset-x-0 bottom-4 z-40 mx-auto flex w-fit max-w-[calc(100vw-2rem)] items-center gap-1 rounded-full border border-[var(--border)] bg-[var(--surface)] px-2 py-1.5 shadow-[var(--shadow-pop)]"
    >
      {voice === null ? (
        <p role="status" className="px-3 text-sm">
          {t("listen.noVoice")}
        </p>
      ) : (
        <>
          <button type="button" className={button} disabled={at === 0} onClick={() => setAt(at - 1)} aria-label={t("listen.back")} title={t("listen.back")}>
            <SkipBack className="h-4 w-4" />
          </button>
          <button
            type="button"
            className={`${button} bg-[var(--accent)] text-[var(--accent-ink)] hover:bg-[var(--accent)]`}
            disabled={!voice}
            onClick={() => setPlaying(!playing)}
            aria-label={t(playing ? "listen.pause" : "listen.play")}
            title={t(playing ? "listen.pause" : "listen.play")}
          >
            {playing ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
          </button>
          <button type="button" className={button} disabled={at + 1 >= parts.length} onClick={() => setAt(at + 1)} aria-label={t("listen.next")} title={t("listen.next")}>
            <SkipForward className="h-4 w-4" />
          </button>
          <button
            type="button"
            className="h-10 min-w-14 rounded-full px-2 text-sm font-medium tabular-nums hover:bg-[var(--surface-2)]"
            aria-label={`${t("listen.rate")}: ${rate}×`}
            title={t("listen.rate")}
            onClick={() => {
              const next = RATES[(RATES.indexOf(rate) + 1) % RATES.length];
              writeStored(RATE_KEY, String(next));
              setRate(next);
            }}
          >
            {rate}×
          </button>
          <span className="px-1 text-xs tabular-nums text-[var(--muted)]">
            {parts.length ? at + 1 : 0} / {parts.length}
          </span>
        </>
      )}
      <button type="button" className={button} onClick={onClose} aria-label={t("reader.close")} title={t("reader.close")}>
        <X className="h-4 w-4" />
      </button>
    </div>
  );
}
