import { lazy, Suspense, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Bot, Check, Code2, Copy, FileText, Focus, GitCompare, MoreHorizontal, QrCode, Volume2 } from "lucide-react";
import { EmbedDialog } from "@/components/EmbedDialog";
import { writeToClipboard } from "@/components/CopyButton";
import { Menu, menuItemClass } from "@/components/ui/menu";
import type { VersionInfo } from "@/lib/api";
import { setFocusMode } from "@/lib/focusMode";
import { useI18n } from "@/lib/i18n";
import { speechAvailable } from "@/lib/speech";

// Brings the encoder with it, for something opened rarely.
const PageQrCode = lazy(() => import("@/components/PageQrCode").then((m) => ({ default: m.PageQrCode })));

/** Assistants that take a question in their address. Nothing is sent before
 *  the reader follows the link, and then only the page's public address. */
const ASSISTANTS: [string, (prompt: string) => string][] = [
  ["Claude", (prompt) => `https://claude.ai/new?q=${encodeURIComponent(prompt)}`],
  ["ChatGPT", (prompt) => `https://chatgpt.com/?q=${encodeURIComponent(prompt)}`],
];

/** Everything a reader can do with a page now and then, behind one button. */
export function PageMenu({
  title,
  markdown,
  isPrivate,
  versions,
  onListen,
}: {
  title: string;
  markdown: string;
  /** An assistant could not open the page, so it is not offered. */
  isPrivate: boolean;
  versions: VersionInfo | null;
  onListen: () => void;
}) {
  const { t } = useI18n();
  const [qr, setQr] = useState(false);
  const [embedding, setEmbedding] = useState(false);
  const [copied, setCopied] = useState<"" | "yes" | "no">("");
  useEffect(() => {
    if (!copied) return;
    const timer = window.setTimeout(() => setCopied(""), 2500);
    return () => window.clearTimeout(timer);
  }, [copied]);

  const address = window.location.origin + window.location.pathname;
  const markdownAddress = `${address.replace(/\/$/, "")}.md`;
  const other = comparableVersions(versions)[0];

  return (
    <>
      <span role="status" className={copied ? "mr-2 text-xs text-[var(--muted)]" : "sr-only"}>
        {copied && t(copied === "yes" ? "page.copied" : "page.copyFailed")}
      </span>
      <div className="reader-chrome">
        <Menu
          label={t("pageMenu.label")}
          hideLabel
          variant="ghost"
          size="icon"
          align="right"
          className="w-72"
          icon={copied === "yes" ? <Check className="h-4 w-4" /> : <MoreHorizontal className="h-4 w-4" />}
        >
          <button
            type="button"
            className={menuItemClass}
            onClick={async () => {
              const heading = /^\s*#\s/.test(markdown) ? "" : `# ${title}\n\n`;
              setCopied((await writeToClipboard(heading + markdown)) ? "yes" : "no");
            }}
          >
            <Copy aria-hidden="true" />
            {t("pageMenu.copy")}
          </button>
          <a href={markdownAddress} target="_blank" rel="noopener" className={menuItemClass}>
            <FileText aria-hidden="true" />
            {t("pageMenu.markdown")}
          </a>
          {!isPrivate &&
            ASSISTANTS.map(([name, link]) => (
              <a
                key={name}
                href={link(t("pageMenu.prompt").replace("{url}", markdownAddress))}
                target="_blank"
                rel="noopener noreferrer"
                className={menuItemClass}
              >
                <Bot aria-hidden="true" />
                {t("pageMenu.ask").replace("{name}", name)}
              </a>
            ))}
          <hr className="my-1.5 border-[var(--border)]" />
          {speechAvailable() && (
            <button type="button" className={menuItemClass} onClick={onListen}>
              <Volume2 aria-hidden="true" />
              {t("pageMenu.listen")}
            </button>
          )}
          <button type="button" className={menuItemClass} onClick={() => setFocusMode(true)}>
            <Focus aria-hidden="true" />
            <span className="flex-1">{t("pageMenu.focus")}</span>
            <kbd className="rounded border border-[var(--border)] px-1.5 text-xs text-[var(--muted)]">f</kbd>
          </button>
          <button type="button" className={menuItemClass} onClick={() => setQr(true)}>
            <QrCode aria-hidden="true" />
            {t("pageMenu.qr")}
          </button>
          {!isPrivate && (
            <button type="button" className={menuItemClass} onClick={() => setEmbedding(true)}>
              <Code2 aria-hidden="true" />
              {t("embed.menu")}
            </button>
          )}
          {other && (
            <Link to={`?compare=${encodeURIComponent(other)}`} className={menuItemClass}>
              <GitCompare aria-hidden="true" />
              {t("pageMenu.compare")}
            </Link>
          )}
        </Menu>
      </div>
      {embedding && <EmbedDialog address={address} title={title} onClose={() => setEmbedding(false)} />}
      {qr && (
        <Suspense fallback={null}>
          <PageQrCode address={address} onClose={() => setQr(false)} />
        </Suspense>
      )}
    </>
  );
}

/** The versions this page also exists in, newest first. */
export function comparableVersions(versions: VersionInfo | null): string[] {
  if (!versions) return [];
  return [versions.current_id, ...versions.frozen.map((v) => v.id)].filter(
    (id) => id !== versions.selected && (versions.available === null || versions.available.includes(id)),
  );
}
