import { useEffect, useState } from "react";
import { flushSync } from "react-dom";
import { useI18n } from "@/lib/i18n";

/**
 * The addresses behind a page's links, numbered, at the foot of a printout.
 *
 * Written behind each link they would tear sentences and table cells apart,
 * and the links to other pages of the site would not say where they lead at
 * all. Collected when printing starts, from the page as it then stands.
 */
export function PrintLinks() {
  const { t } = useI18n();
  const [links, setLinks] = useState<string[]>([]);

  useEffect(() => {
    const collect = () => {
      const found: string[] = [];
      document.querySelectorAll<HTMLAnchorElement>(".markdown-body a[href]").forEach((link) => {
        const target = link.getAttribute("href") ?? "";
        if (!target || target.startsWith("#")) return;
        // An address that is its own text needs no number.
        const address = decodeURI(link.href);
        if (link.textContent?.trim().replace(/\/$/, "") === address.replace(/\/$/, "")) return;
        let number = found.indexOf(address) + 1;
        if (!number) number = found.push(address);
        link.dataset.printRef = String(number);
      });
      // Now, not on the next frame: the browser is about to take its picture.
      flushSync(() => setLinks(found));
    };
    const forget = () => document.querySelectorAll<HTMLElement>("[data-print-ref]").forEach((link) => delete link.dataset.printRef);
    window.addEventListener("beforeprint", collect);
    window.addEventListener("afterprint", forget);
    return () => {
      window.removeEventListener("beforeprint", collect);
      window.removeEventListener("afterprint", forget);
    };
  }, []);

  if (!links.length) return null;
  return (
    <section className="print-links" aria-hidden="true">
      <h2>{t("print.links")}</h2>
      <ol>
        {links.map((link) => (
          <li key={link}>{link}</li>
        ))}
      </ol>
    </section>
  );
}
