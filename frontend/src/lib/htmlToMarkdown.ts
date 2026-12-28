/**
 * Text copied from Word, Google Docs or a web page, as Markdown: what the
 * clipboard's HTML says about headings, lists, tables, links and emphasis.
 * Everything about its looks is dropped.
 */

/** Whether the HTML says anything the plain text does not. Code editors put
 *  HTML on the clipboard as well, for the colours: there the plain text IS
 *  what was copied. */
export function worthConverting(html: string): boolean {
  if (/<meta[^>]+vscode|\bdata-vscode|class="?(?:hljs|monaco)|<!--\s*vscode/i.test(html)) return false;
  const body = new DOMParser().parseFromString(html, "text/html").body;
  if (body.children.length === 1 && body.firstElementChild?.tagName === "PRE") return false;
  return Boolean(
    body.querySelector("h1,h2,h3,h4,h5,h6,li,table,a[href],strong,em,p[class*='MsoListParagraph']") ||
      [...body.querySelectorAll("b,i")].some((element) => !isWrapper(element)),
  );
}

/** Google Docs wraps everything it copies in one <b style="font-weight:normal">. */
function isWrapper(element: Element): boolean {
  return /font-weight:\s*(normal|400)/i.test(element.getAttribute("style") ?? "") || element.id.startsWith("docs-internal");
}

const BLOCKS = "address,article,aside,blockquote,div,dl,fieldset,figure,footer,form,h1,h2,h3,h4,h5,h6,header,hr,main,nav,ol,p,pre,section,table,ul";

export function htmlToMarkdown(html: string): string {
  const body = new DOMParser().parseFromString(html, "text/html").body;
  body.querySelectorAll("script,style,meta,link,title,head,template").forEach((element) => element.remove());
  return blocks(body)
    .join("\n\n")
    .replace(/[ \t]+$/gm, "")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

function blocks(parent: Element): string[] {
  const out: string[] = [];
  let line = "";
  const flush = () => {
    const text = tidy(line);
    if (text) out.push(text);
    line = "";
  };
  // Word's lists are paragraphs that only look like one.
  let wordList: string[] = [];
  const flushList = () => {
    if (wordList.length) out.push(wordList.join("\n"));
    wordList = [];
  };
  for (const node of parent.childNodes) {
    if (!(node instanceof Element) || !node.matches(BLOCKS)) {
      if (node instanceof Element && node.querySelector(BLOCKS)) {
        flush();
        flushList();
        out.push(...blocks(node));
      } else line += inline(node);
      continue;
    }
    flush();
    const item = wordItem(node);
    if (item) {
      wordList.push(item);
      continue;
    }
    flushList();
    out.push(...block(node));
  }
  flush();
  flushList();
  return out;
}

function block(element: Element): string[] {
  const tag = element.tagName;
  if (/^H[1-6]$/.test(tag)) {
    const text = tidy(inlineOf(element)).replace(/\*\*/g, "").replace(/\n/g, " ");
    return text ? [`${"#".repeat(Number(tag[1]))} ${text}`] : [];
  }
  if (tag === "HR") return ["---"];
  if (tag === "PRE") {
    const code = (element.textContent ?? "").replace(/\n$/, "");
    const fence = code.includes("```") ? "````" : "```";
    return [`${fence}\n${code}\n${fence}`];
  }
  if (tag === "UL" || tag === "OL") return [list(element, "")];
  if (tag === "TABLE") return [table(element)].filter(Boolean);
  if (tag === "BLOCKQUOTE") {
    const inner = blocks(element).join("\n\n");
    return inner ? [inner.split("\n").map((l) => (l ? `> ${l}` : ">")).join("\n")] : [];
  }
  return blocks(element);
}

function wordItem(element: Element): string | null {
  const style = element.getAttribute("style") ?? "";
  const level = /mso-list:\s*l\d+\s+level(\d+)/i.exec(style)?.[1];
  if (!level) return null;
  const copy = element.cloneNode(true) as Element;
  let marker = "";
  copy.querySelectorAll("[style*='mso-list']").forEach((part) => {
    if (/mso-list:\s*ignore/i.test(part.getAttribute("style") ?? "")) {
      marker = (part.textContent ?? "").trim();
      part.remove();
    }
  });
  const text = tidy(inlineOf(copy)).replace(/\n/g, " ");
  if (!text) return null;
  return `${"    ".repeat(Number(level) - 1)}${/^\(?[\da-z]+[.)]/i.test(marker) ? "1." : "-"} ${text}`;
}

function list(element: Element, indent: string): string {
  const ordered = element.tagName === "OL";
  const lines: string[] = [];
  let number = Number(element.getAttribute("start")) || 1;
  let deeper = indent + "  ";
  for (const child of element.children) {
    if (child.tagName === "UL" || child.tagName === "OL") {
      // Google Docs puts a nested list next to its item instead of in it.
      lines.push(list(child, deeper));
      continue;
    }
    if (child.tagName !== "LI") continue;
    const marker = ordered ? `${number}. ` : "- ";
    number += 1;
    deeper = indent + " ".repeat(marker.length);
    const nested = [...child.children].filter((c) => c.tagName === "UL" || c.tagName === "OL");
    const copy = child.cloneNode(true) as Element;
    [...copy.children].filter((c) => c.tagName === "UL" || c.tagName === "OL").forEach((c) => c.remove());
    const text = blocks(copy).join("\n\n");
    lines.push(indent + marker + text.split("\n").map((l, i) => (i && l ? deeper + l : l)).join("\n"));
    nested.forEach((inner) => lines.push(list(inner, deeper)));
  }
  return lines.join("\n");
}

function table(element: Element): string {
  const rows = [...element.querySelectorAll("tr")]
    .filter((row) => row.closest("table") === element)
    .map((row) =>
      [...row.children]
        .filter((cell) => cell.tagName === "TD" || cell.tagName === "TH")
        .flatMap((cell) => {
          const text = blocks(cell).join("<br>").replace(/\n+/g, "<br>").replace(/\|/g, "\\|");
          const span = Math.min(Number(cell.getAttribute("colspan")) || 1, 50);
          return [text, ...Array<string>(span - 1).fill("")];
        }),
    )
    .filter((row) => row.some(Boolean));
  if (rows.length === 0) return "";
  const width = Math.max(...rows.map((row) => row.length));
  // One cell is a page's layout, not a table.
  if (width === 1 && rows.length === 1) return rows[0][0].replace(/<br>/g, "\n\n").replace(/\\\|/g, "|");
  const line = (row: string[]) => `| ${[...row, ...Array<string>(width - row.length).fill("")].join(" | ")} |`;
  return [line(rows[0]), `|${" --- |".repeat(width)}`, ...rows.slice(1).map(line)].join("\n");
}

function inlineOf(element: Element): string {
  return [...element.childNodes].map(inline).join("");
}

function inline(node: Node): string {
  if (node.nodeType === Node.TEXT_NODE) return escapeText((node.textContent ?? "").replace(/[\s\u00a0]+/g, " "));
  if (!(node instanceof Element)) return "";
  const tag = node.tagName;
  if (tag === "BR") return "\n";
  if (tag === "IMG") {
    const src = node.getAttribute("src") ?? "";
    return /^https?:\/\//i.test(src) ? `![${node.getAttribute("alt") ?? ""}](${src})` : "";
  }
  if (tag === "CODE" || tag === "KBD" || tag === "TT") {
    const code = node.textContent ?? "";
    return code.includes("`") ? `\`\` ${code} \`\`` : code && `\`${code}\``;
  }
  const text = inlineOf(node);
  if (!text.trim()) return text;
  if (tag === "A") {
    const href = node.getAttribute("href") ?? "";
    return /^(https?:|mailto:)/i.test(href) ? around(text, "[", `](${href.replace(/[()\s]/g, encodeURIComponent)})`) : text;
  }
  const style = isWrapper(node) ? "" : (node.getAttribute("style") ?? "");
  let out = text;
  if (tag === "S" || tag === "DEL" || tag === "STRIKE" || /line-through/i.test(style)) out = around(out, "~~", "~~");
  if (tag === "I" || tag === "EM" || /font-style:\s*italic/i.test(style)) out = around(out, "*", "*");
  if (!isWrapper(node) && (tag === "B" || tag === "STRONG" || /font-weight:\s*(bold|[6-9]00)/i.test(style))) {
    if (!out.includes("**")) out = around(out, "**", "**");
  }
  return out;
}

/** The marks go around the words, not around the spaces beside them:
 *  "** bold**" is not bold. */
function around(text: string, before: string, after: string): string {
  const [, lead, core, trail] = /^(\s*)([\s\S]*?)(\s*)$/.exec(text)!;
  return core ? `${lead}${before}${core}${after}${trail}` : text;
}

function escapeText(text: string): string {
  return text.replace(/([\\`*_[\]])/g, "\\$1").replace(/<(?=[a-z/!])/gi, "\\<");
}

function tidy(text: string): string {
  return text
    .split("\n")
    .map((line) => line.trim())
    .join("  \n")
    .replace(/^(?: {2}\n)+|(?: {2}\n)+$/g, "")
    // A sentence that starts like a list or a heading stays a sentence.
    .replace(/^(\d+)([.)])(?= )/gm, "$1\\$2")
    .replace(/^([-+]|#{1,6})(?= )/gm, "\\$1")
    .trim();
}
