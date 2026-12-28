import { Children, isValidElement, useState, type CSSProperties, type ReactNode } from "react";
import { InsideLink } from "@/components/ZoomImage";
import { useI18n } from "@/lib/i18n";

/**
 * Two images over each other with a slider between them (`<!-- compare -->`).
 * The slider is a range input laid over the images, so it works with a mouse,
 * a finger and the arrow keys without any code of ours.
 */
export function Compare({ children }: { children: ReactNode }) {
  const { t } = useI18n();
  const [split, setSplit] = useState(50);
  const [before, after] = Children.toArray(children).filter(isValidElement);
  return (
    // Not images to enlarge: a click here moves the slider.
    <InsideLink.Provider value={true}>
      <div className="compare" style={{ "--split": `${split}%` } as CSSProperties}>
        <div className="compare-after">{after}</div>
        <div className="compare-before">{before}</div>
        <span className="compare-line" aria-hidden="true" />
        <input
          type="range"
          min={0}
          max={100}
          value={split}
          aria-label={t("blocks.compare")}
          onChange={(e) => setSplit(Number(e.target.value))}
        />
      </div>
    </InsideLink.Provider>
  );
}
