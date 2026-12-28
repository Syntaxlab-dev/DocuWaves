/** Pages inside other sites: `?embed=1` shows the text without the header,
 *  the contents and the footer; `?embed=help` is the same with a small bar
 *  for the help window (public/help.js).
 *
 *  Read once, when the page loads, and kept for the life of the frame: the
 *  links inside don't carry the parameter, and following one must not bring
 *  the header back. */
export type EmbedMode = "" | "page" | "help";

export function embedMode(search: string): EmbedMode {
  const value = new URLSearchParams(search).get("embed");
  return value === "help" ? "help" : value === "1" ? "page" : "";
}

export const embedded: EmbedMode = typeof window === "undefined" ? "" : embedMode(window.location.search);

/** The address to frame, and the tag to paste. */
export function embedCode(address: string, title: string, height: number): string {
  const quoted = title.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;");
  return `<iframe src="${address}?embed=1" title="${quoted}" loading="lazy" style="width:100%;height:${height}px;border:0"></iframe>`;
}

if (embedded) {
  document.documentElement.dataset.embed = embedded;
  // Another site inside the frame is at best refused and at worst mistaken
  // for a part of the host: everything that leaves goes to a tab.
  document.addEventListener(
    "click",
    (event) => {
      const link = (event.target as Element | null)?.closest?.("a[href]") as HTMLAnchorElement | null;
      if (link && link.origin !== window.location.origin && /^https?:$/.test(link.protocol)) {
        link.target = "_blank";
        link.rel = "noopener noreferrer";
      }
    },
    true,
  );
  if (embedded === "help") {
    // The keyboard is in here, the window to close is out there. Not while
    // something of our own is open that Escape closes first.
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && !event.defaultPrevented && !document.querySelector('[aria-modal="true"], dialog[open]')) {
        window.parent.postMessage("docuwaves:close", "*");
      }
    });
  }
}
