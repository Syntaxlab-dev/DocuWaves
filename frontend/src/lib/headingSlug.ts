/** The id of a heading, from its text. In a file of its own because both
 *  lib/headings.ts and lib/blockGroups.ts need it, and the first of them
 *  also needs the second. */
export function slugifyHeading(text: string): string {
  const slug = text
    .toLowerCase()
    // \p{L}/\p{N} rather than a-z0-9: this instance's docs are written in
    // German too, and mangling "Fehlerbehebung für Umlaute" into an
    // ASCII-only id would make deep links unreadable for no benefit --
    // a fragment is percent-encoded by the browser either way.
    .replace(/[^\p{L}\p{N}\s-]/gu, "")
    .trim()
    .replace(/[\s-]+/g, "-");
  return slug || "section";
}
