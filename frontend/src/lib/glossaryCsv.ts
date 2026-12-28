import { parseCsv } from "@/lib/csv";

const HEADINGS = /^(term|terms|begriff|begriffe|wort|word|abkürzung|abbreviation)$/i;

/** A value YAML reads back as the same text. JSON strings are YAML strings. */
function scalar(text: string): string {
  return /^[\p{L}][\p{L}\p{N} .,()/'-]*$/u.test(text) && !/^(true|false|yes|no|on|off|null|y|n)$/i.test(text) && !text.endsWith(" ")
    ? text
    : JSON.stringify(text);
}

/**
 * Two columns of a spreadsheet, term and meaning, as further lines of a
 * glossary. Terms the glossary already has are left alone: the file somebody
 * wrote by hand is worth more than an old export.
 */
export function addGlossaryCsv(glossary: string, csv: string): { text: string; added: number; known: number } {
  const have = new Set(
    [...glossary.matchAll(/^(?:"((?:[^"\\]|\\.)*)"|'((?:[^']|'')*)'|([^\s#:][^:\n]*?))\s*:(?=\s|$)/gm)].map((m) =>
      (m[1] ?? m[2] ?? m[3]).toLowerCase(),
    ),
  );
  const lines: string[] = [];
  let known = 0;
  parseCsv(csv.replace(/^\uFEFF/, "")).rows.forEach(([term = "", meaning = ""], index) => {
    const text = meaning.replace(/\s+/g, " ").trim();
    if (!term || !text || (index === 0 && HEADINGS.test(term))) return;
    if (have.has(term.toLowerCase())) {
      known += 1;
      return;
    }
    have.add(term.toLowerCase());
    lines.push(`${scalar(term)}: ${scalar(text)}`);
  });
  const start = glossary && !glossary.endsWith("\n") ? `${glossary}\n` : glossary;
  return { text: lines.length ? `${start}${lines.join("\n")}\n` : glossary, added: lines.length, known };
}
