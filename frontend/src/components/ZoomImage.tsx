// An image in the text that opens large on click: a dark overlay with the
// image fitted to the screen, a second click (or the zoom button) shows it
// at full size to pan around in, Escape or a click beside it closes. The
// arrow keys, or the buttons at the sides, go through the page's images.
// Images inside a link keep being links.
import { createContext, useContext, useEffect, useRef, useState, type ImgHTMLAttributes } from "react";
import { createPortal } from "react-dom";
import { ChevronLeft, ChevronRight, X, ZoomIn, ZoomOut } from "lucide-react";
import { useI18n } from "@/lib/i18n";

/** True inside a Markdown link: an image there is the link's content, and a
 *  button inside an <a> would be invalid markup, so it stays a plain image. */
export const InsideLink = createContext(false);

type Shown = { src: string; alt: string; title: string };

/** Every image of the page that opens large and is not hidden behind a tab. */
function pageImages(): HTMLImageElement[] {
  return [...document.querySelectorAll<HTMLImageElement>(".markdown-body .zoom-trigger img")].filter(
    (img) => img.getClientRects().length > 0,
  );
}

export function ZoomImage(props: ImgHTMLAttributes<HTMLImageElement>) {
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  const [zoomed, setZoomed] = useState(false);
  const [images, setImages] = useState<Shown[]>([]);
  const [index, setIndex] = useState(0);
  const closeButton = useRef<HTMLButtonElement>(null);
  const opener = useRef<HTMLButtonElement>(null);
  const inLink = useContext(InsideLink);

  useEffect(() => {
    if (!open) return;
    closeButton.current?.focus();
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const back = opener.current;
    return () => {
      document.body.style.overflow = overflow;
      back?.focus();
    };
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.stopPropagation();
        setOpen(false);
      }
      const step = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
      // Enlarged, the arrow keys move around in the image instead.
      if (step && !zoomed) go(index + step);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  });

  function go(to: number) {
    if (to < 0 || to >= images.length) return;
    setZoomed(false);
    setIndex(to);
  }

  const show = () => {
    const all = pageImages();
    const own = opener.current?.querySelector("img") ?? null;
    setImages(all.map((img) => ({ src: img.src, alt: img.alt, title: img.title })));
    setIndex(Math.max(0, own ? all.indexOf(own) : 0));
    setZoomed(false);
    setOpen(true);
  };

  const shown: Shown = images[index] ?? { src: props.src ?? "", alt: props.alt ?? "", title: props.title ?? "" };
  const side =
    "absolute top-1/2 z-10 grid h-11 w-11 -translate-y-1/2 place-items-center rounded-full bg-white/15 text-white hover:bg-white/25 disabled:invisible";

  return (
    <>
      {inLink ? (
        <img {...props} />
      ) : (
        <button
          type="button"
          ref={opener}
          className="zoom-trigger"
          onClick={show}
          aria-label={props.alt ? `${t("reader.enlarge")}: ${props.alt}` : t("reader.enlarge")}
        >
          <img {...props} />
        </button>
      )}
      {open &&
        createPortal(
          <div
            role="dialog"
            aria-modal="true"
            aria-label={shown.alt || t("reader.enlarge")}
            className="lightbox fixed inset-0 z-[90] flex bg-black/85"
            onClick={(e) => e.target === e.currentTarget && setOpen(false)}
          >
            {images.length > 1 && (
              <>
                <span role="status" className="absolute top-5 left-5 text-sm text-white/85 tabular-nums">
                  {index + 1} / {images.length}
                </span>
                <button type="button" className={`${side} left-3`} disabled={index === 0} aria-label={t("reader.previousImage")} onClick={() => go(index - 1)}>
                  <ChevronLeft className="h-6 w-6" />
                </button>
                <button type="button" className={`${side} right-3`} disabled={index === images.length - 1} aria-label={t("reader.nextImage")} onClick={() => go(index + 1)}>
                  <ChevronRight className="h-6 w-6" />
                </button>
              </>
            )}
            <div className="absolute top-3 right-3 z-10 flex gap-2">
              <button
                type="button"
                aria-label={zoomed ? t("reader.zoomOut") : t("reader.zoomIn")}
                onClick={() => setZoomed((z) => !z)}
                className="flex h-9 w-9 items-center justify-center rounded-full bg-white/15 text-white hover:bg-white/25"
              >
                {zoomed ? <ZoomOut className="h-4 w-4" /> : <ZoomIn className="h-4 w-4" />}
              </button>
              <button
                ref={closeButton}
                type="button"
                aria-label={t("reader.close")}
                onClick={() => setOpen(false)}
                className="flex h-9 w-9 items-center justify-center rounded-full bg-white/15 text-white hover:bg-white/25"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div
              className={`m-auto max-h-full max-w-full ${zoomed ? "overflow-auto" : "flex items-center justify-center p-6"}`}
              onClick={(e) => e.target === e.currentTarget && setOpen(false)}
            >
              <img
                src={shown.src}
                alt={shown.alt}
                onClick={() => setZoomed((z) => !z)}
                className={
                  zoomed
                    ? "max-w-none cursor-zoom-out"
                    : "max-h-[calc(100vh-3rem)] max-w-[calc(100vw-3rem)] cursor-zoom-in rounded object-contain shadow-2xl"
                }
              />
            </div>
            {shown.title && (
              <p className="pointer-events-none absolute inset-x-0 bottom-3 text-center text-sm text-white/85">{shown.title}</p>
            )}
          </div>,
          document.body,
        )}
    </>
  );
}
