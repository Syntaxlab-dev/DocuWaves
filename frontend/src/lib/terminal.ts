/** Fence languages for something typed into a terminal and what it answered. */
export const TERMINAL_LANGUAGES = new Set(["console", "terminal", "shellsession"]);

const PROMPT = /^(?:\$|%|>|#|PS [^>]*>|[\w.-]+@[\w.-]+[^$#\s]*\s?[$#])\s+(.*)$/;

/** The commands of a terminal block without prompts and output, for the copy
 *  button. A block without a single prompt is copied as it is. */
export function commandsOf(text: string): string {
  const lines = text.replace(/\n$/, "").split("\n");
  // `#` is root's prompt, but also a comment: only where nothing else prompts.
  const withoutHash = lines.some((line) => PROMPT.test(line) && !line.startsWith("#"));
  const commands: string[] = [];
  let continued = false;
  for (const line of lines) {
    const match = line.startsWith("#") && withoutHash ? null : PROMPT.exec(line);
    if (match) commands.push(match[1]);
    else if (continued) commands.push(line.replace(/^> /, ""));
    continued = (match !== null || continued) && line.endsWith("\\");
  }
  return commands.length ? commands.join("\n") : text;
}
