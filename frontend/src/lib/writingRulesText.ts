/** The words a site avoids as text, one `avoid = better` per line, and back.
 *  Nothing on the right means "leave it out", and then the `=` may go too. */
export function rulesToLines(rules: Record<string, string>): string {
  return Object.entries(rules)
    .map(([word, better]) => (better ? `${word} = ${better}` : word))
    .join("\n");
}

export function rulesFromLines(text: string): { rules: Record<string, string>; badLine: number | null } {
  const rules: Record<string, string> = {};
  let badLine: number | null = null;
  text.split("\n").forEach((line, index) => {
    if (!line.trim()) return;
    const at = line.indexOf("=");
    const word = (at < 0 ? line : line.slice(0, at)).trim();
    const better = at < 0 ? "" : line.slice(at + 1).trim();
    if (word && word !== better) rules[word] = better;
    else badLine ??= index + 1;
  });
  return { rules, badLine };
}
