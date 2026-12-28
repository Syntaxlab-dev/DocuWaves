import { useEffect, useId, useRef, useState } from "react";
import { DataTable } from "@/components/blocks/CsvTable";
import { chartData, ticks } from "@/lib/chart";
import { useI18n } from "@/lib/i18n";

/** Until it is measured, and on paper. */
const DEFAULT_WIDTH = 640;
const HEIGHT = 260;
const PAD = { top: 12, right: 12, bottom: 30 };
const MAX_BAR = 24;

/** A bar with a rounded end, square where it stands on the baseline. */
function barPath(x: number, width: number, zero: number, end: number): string {
  const r = Math.min(4, width / 2, Math.abs(end - zero));
  const s = end < zero ? 1 : -1;
  return `M${x},${zero}V${end + s * r}Q${x},${end} ${x + r},${end}H${x + width - r}Q${x + width},${end} ${x + width},${end + s * r}V${zero}Z`;
}

/**
 * A small chart from a table in the page:
 *
 *     ```chart line title="Downloads"
 *     Month, Linux, macOS
 *     Jan, 120, 80
 *     ```
 *
 * Bars or lines, one scale, up to four series. The numbers are always there
 * as a table underneath, for a screen reader, for copying, and for whoever
 * cannot tell the colours apart.
 */
export function DataChart({ source, kind, title }: { source: string; kind: "bar" | "line"; title: string }) {
  const { t, lang } = useI18n();
  const [active, setActive] = useState<number | null>(null);
  const titleId = useId();
  const plot = useRef<HTMLDivElement>(null);
  // Drawn at the size it has, so the text stays readable on a phone instead
  // of shrinking with the picture.
  const [width, setWidth] = useState(DEFAULT_WIDTH);
  useEffect(() => {
    if (!plot.current || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(240, Math.round(entry.contentRect.width))));
    observer.observe(plot.current);
    return () => observer.disconnect();
  }, []);
  const data = chartData(source);
  if (!data) {
    return (
      <div className="code-block">
        <pre>
          <code>{source}</code>
        </pre>
        <p className="mermaid-error">{t("blocks.chartFailed")}</p>
      </div>
    );
  }
  const { labels, series } = data;
  const number = new Intl.NumberFormat(lang === "de" ? "de-DE" : "en-GB", { maximumFractionDigits: 6 });
  const scale = ticks(series.flatMap((s) => s.values));
  const shownTicks = scale.map((v) => number.format(v));
  const left = Math.max(...shownTicks.map((text) => text.length)) * 7 + 14;
  const plotWidth = width - left - PAD.right;
  const plotHeight = HEIGHT - PAD.top - PAD.bottom;
  const [low, high] = [scale[0], scale[scale.length - 1]];
  const y = (value: number) => PAD.top + ((high - value) / (high - low)) * plotHeight;
  const band = plotWidth / labels.length;
  const center = (i: number) => left + band * (i + 0.5);
  const barWidth = Math.max(1, Math.min(MAX_BAR, (band * 0.7) / series.length - 2));
  // Only as many labels along the bottom as fit side by side.
  const longest = Math.max(...labels.map((text) => Math.min(text.length, 14))) * 6.5 + 10;
  const every = Math.max(1, Math.ceil(longest / band));

  return (
    <figure className="chart" aria-labelledby={title ? titleId : undefined}>
      {title && <figcaption id={titleId}>{title}</figcaption>}
      {series.length > 1 && (
        <ul className="chart-legend">
          {series.map((s, i) => (
            <li key={i}>
              <span style={{ background: `var(--series-${i + 1})` }} aria-hidden="true" />
              {s.name}
            </li>
          ))}
        </ul>
      )}
      <div className="chart-plot" ref={plot} onMouseLeave={() => setActive(null)}>
        <svg viewBox={`0 0 ${width} ${HEIGHT}`} role="img" aria-label={title || t("blocks.chart")}>
          {scale.map((value, i) => (
            <g key={value}>
              <line x1={left} x2={width - PAD.right} y1={y(value)} y2={y(value)} className={value === 0 ? "chart-zero" : "chart-grid"} />
              <text x={left - 8} y={y(value) + 4} textAnchor="end">
                {shownTicks[i]}
              </text>
            </g>
          ))}
          {labels.map((label, i) =>
            i % every === 0 ? (
              <text key={i} x={center(i)} y={HEIGHT - 8} textAnchor="middle">
                {label.length > 14 ? `${label.slice(0, 13)}…` : label}
              </text>
            ) : null,
          )}
          {active !== null && kind === "line" && (
            <line x1={center(active)} x2={center(active)} y1={PAD.top} y2={HEIGHT - PAD.bottom} className="chart-cursor" />
          )}
          {series.map((s, i) => {
            const color = series.length > 1 ? `var(--series-${i + 1})` : "var(--accent)";
            if (kind === "bar") {
              const from = (index: number) => center(index) - ((barWidth + 2) * series.length - 2) / 2 + i * (barWidth + 2);
              return (
                <g key={i} fill={color}>
                  {s.values.map((v, index) =>
                    v === null || v === 0 ? null : (
                      <path
                        key={index}
                        d={barPath(from(index), barWidth, y(0), y(v))}
                        opacity={active === null || active === index ? 1 : 0.45}
                      />
                    ),
                  )}
                </g>
              );
            }
            // Broken where a value is missing.
            let pen = "M";
            const path = s.values
              .map((v, index) => {
                if (v === null) {
                  pen = "M";
                  return "";
                }
                const part = `${pen}${center(index)},${y(v)}`;
                pen = "L";
                return part;
              })
              .join("");
            const alone = (index: number) => s.values[index - 1] == null && s.values[index + 1] == null;
            return (
              <g key={i}>
                <path d={path} fill="none" stroke={color} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
                {s.values.map((v, index) =>
                  v !== null && (active === index || alone(index)) ? (
                    <circle key={index} cx={center(index)} cy={y(v)} r={4} fill={color} stroke="var(--surface)" strokeWidth={2} />
                  ) : null,
                )}
              </g>
            );
          })}
          {/* The whole height of a point answers the pointer, not just its mark. */}
          {labels.map((_, i) => (
            <rect
              key={i}
              x={left + band * i}
              y={PAD.top}
              width={band}
              height={plotHeight}
              fill="transparent"
              onMouseEnter={() => setActive(i)}
              onClick={() => setActive(i)}
            />
          ))}
        </svg>
        {active !== null && (
          <div
            className="chart-tip"
            style={
              active < labels.length / 2
                ? { left: `${((center(active) + 10) / width) * 100}%` }
                : { right: `${((width - center(active) + 10) / width) * 100}%` }
            }
          >
            <strong>{labels[active]}</strong>
            {series.map((s, i) => (
              <span key={i}>
                {series.length > 1 && <i style={{ background: `var(--series-${i + 1})` }} />}
                {s.name}: {s.values[active] === null ? "–" : number.format(s.values[active]!)}
              </span>
            ))}
          </div>
        )}
      </div>
      <details className="chart-data">
        <summary>{t("blocks.chartTable")}</summary>
        <DataTable rows={data.rows} delimiter={data.delimiter} />
      </details>
    </figure>
  );
}
