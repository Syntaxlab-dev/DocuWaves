/**
 * Reading a page aloud with the browser's own voices.
 *
 * Only voices that run on the reader's device (`localService`) are used: some
 * browsers also list voices that send every sentence to their maker's
 * servers, and pressing "listen" must not quietly do that.
 */
export function speechAvailable(): boolean {
  return typeof window !== "undefined" && "speechSynthesis" in window && "SpeechSynthesisUtterance" in window;
}

export type VoiceLike = { lang: string; localService: boolean; default: boolean };

export function pickVoice<T extends VoiceLike>(voices: T[], lang: string): T | null {
  const want = lang.toLowerCase().split(/[-_]/)[0];
  const fitting = voices.filter((v) => v.localService && v.lang.toLowerCase().split(/[-_]/)[0] === want);
  const exact = fitting.filter((v) => v.lang.toLowerCase().replace("_", "-") === lang.toLowerCase());
  const pool = exact.length ? exact : fitting;
  return pool.find((v) => v.default) ?? pool[0] ?? null;
}

/** Browsers fill the list of voices a moment after it is first asked for. */
export function loadVoices(): Promise<SpeechSynthesisVoice[]> {
  const now = window.speechSynthesis.getVoices();
  if (now.length) return Promise.resolve(now);
  return new Promise((resolve) => {
    const done = () => {
      window.clearTimeout(timer);
      window.speechSynthesis.removeEventListener("voiceschanged", done);
      resolve(window.speechSynthesis.getVoices());
    };
    const timer = window.setTimeout(done, 1500);
    window.speechSynthesis.addEventListener("voiceschanged", done);
  });
}

const SPOKEN = "h2, h3, h4, p, li, dt, dd, blockquote, summary, .code-block, table, .chart";
const SILENT = "button, .heading-anchor, .sr-only, [aria-hidden=true], .katex-html, script, style";

export type SpokenPart = { element: HTMLElement; text: string };

/** The page as a voice would read it: block by block, code and tables named
 *  instead of spelled out. */
export function spokenParts(root: HTMLElement, names: { code: string; table: string; figure: string }): SpokenPart[] {
  const parts: SpokenPart[] = [];
  root.querySelectorAll<HTMLElement>(SPOKEN).forEach((element) => {
    // Hidden behind a tab, or inside something already named as a whole.
    if (element.closest("[hidden], .tabs-print-label")) return;
    if (element.parentElement?.closest(".code-block, table, .chart, .own-values")) return;
    if (element.matches("table")) return void parts.push({ element, text: names.table });
    if (element.matches(".code-block, .chart")) {
      const figure = element.matches(".chart") || element.querySelector(".mermaid-block");
      return void parts.push({ element, text: figure ? names.figure : names.code });
    }
    const copy = element.cloneNode(true) as HTMLElement;
    // What is a part of its own is not read twice.
    copy.querySelectorAll(`${SILENT}, ${SPOKEN}, ul, ol`).forEach((inner) => inner.remove());
    const text = (copy.textContent ?? "").replace(/\s+/g, " ").trim();
    if (text) parts.push({ element, text });
  });
  return parts;
}

/** Sentences of at most about 200 characters: some engines stop in the
 *  middle of anything longer and never say so. */
export function sentences(text: string, limit = 200): string[] {
  const out: string[] = [];
  let current = "";
  const push = () => {
    if (current.trim()) out.push(current.trim());
    current = "";
  };
  for (const piece of text.split(/(?<=[.!?:;])\s+/)) {
    if (current && current.length + piece.length + 1 > limit) push();
    if (piece.length <= limit) {
      current = current ? `${current} ${piece}` : piece;
      continue;
    }
    push();
    for (const word of piece.split(" ")) {
      if (current && current.length + word.length + 1 > limit) push();
      current = current ? `${current} ${word}` : word;
    }
    push();
  }
  push();
  return out;
}
