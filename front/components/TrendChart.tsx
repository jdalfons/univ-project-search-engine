"use client";

import { useEffect, useRef, useState } from "react";

import type { Trend } from "@/lib/types";

const COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"];
const HEIGHT = 260;
const MARGIN = { top: 12, right: 16, bottom: 28, left: 40 };

/** Round integer ticks from 0 up to at least `max`. */
function ticksFor(max: number): number[] {
  const rough = max / 4;
  const power = 10 ** Math.floor(Math.log10(Math.max(rough, 1)));
  const step = Math.max(1, [1, 2, 5, 10].map((m) => m * power).find((s) => s >= rough) ?? 1);
  return Array.from({ length: Math.ceil(max / step) + 1 }, (_, i) => i * step);
}

export function TrendChart({ trend }: { trend: Trend | null }) {
  const container = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(560);
  const [active, setActive] = useState<number | null>(null);

  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(container.current!);
    return () => observer.disconnect();
  }, []);

  const { years, series } = trend ?? { years: [], series: [] };
  const hasData = years.length > 0;
  const ticks = ticksFor(Math.max(1, ...series.flatMap((s) => s.counts)));
  const plotWidth = Math.max(width - MARGIN.left - MARGIN.right, 1);
  const plotHeight = HEIGHT - MARGIN.top - MARGIN.bottom;
  const x = (i: number) =>
    MARGIN.left + (years.length > 1 ? (i / (years.length - 1)) * plotWidth : plotWidth / 2);
  const y = (count: number) => MARGIN.top + plotHeight * (1 - count / ticks[ticks.length - 1]);
  const labelEvery = Math.ceil(years.length / Math.max(1, Math.floor(plotWidth / 48)));

  function onPointerMove(event: React.PointerEvent<SVGSVGElement>) {
    const offset = event.clientX - event.currentTarget.getBoundingClientRect().left - MARGIN.left;
    const index = Math.round((offset / plotWidth) * (years.length - 1));
    setActive(Math.min(Math.max(index, 0), years.length - 1));
  }

  function onKeyDown(event: React.KeyboardEvent) {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (!step) return;
    event.preventDefault();
    setActive((i) => Math.min(Math.max((i ?? 0) + step, 0), years.length - 1));
  }

  return (
    <figure>
      <figcaption>Evolution of word usage over time</figcaption>
      <ul className="legend">
        {series.map((s, i) => (
          <li key={s.word}>
            <span className="key" style={{ background: COLORS[i] }} />
            {s.word}
          </li>
        ))}
      </ul>
      <div className="plot" ref={container}>
        <svg
          width={width}
          height={HEIGHT}
          role="img"
          aria-label={
            hasData
              ? `Word count per year, ${years[0]} to ${years[years.length - 1]}. Use the arrow keys to read values.`
              : "No word usage to show"
          }
          tabIndex={hasData ? 0 : undefined}
          onPointerMove={hasData ? onPointerMove : undefined}
          onPointerLeave={() => setActive(null)}
          onFocus={hasData ? () => setActive((i) => i ?? years.length - 1) : undefined}
          onBlur={() => setActive(null)}
          onKeyDown={hasData ? onKeyDown : undefined}
        >
          {ticks.map((tick) => (
            <g key={tick}>
              <line className="grid" x1={MARGIN.left} x2={width - MARGIN.right} y1={y(tick)} y2={y(tick)} />
              {hasData && (
                <text x={MARGIN.left - 8} y={y(tick)} dy="0.32em" textAnchor="end">
                  {tick}
                </text>
              )}
            </g>
          ))}
          {years.map(
            (year, i) =>
              // Counted from the end, so the latest year is always labelled.
              (years.length - 1 - i) % labelEvery === 0 && (
                <text key={year} x={x(i)} y={HEIGHT - 8} textAnchor="middle">
                  {year}
                </text>
              ),
          )}
          {active !== null && (
            <line className="crosshair" x1={x(active)} x2={x(active)} y1={MARGIN.top} y2={MARGIN.top + plotHeight} />
          )}
          {series.map((s, i) => (
            <g key={s.word}>
              <polyline
                points={s.counts.map((count, j) => `${x(j)},${y(count)}`).join(" ")}
                fill="none"
                stroke={COLORS[i]}
                strokeWidth={2}
                strokeLinejoin="round"
              />
              {s.counts.map(
                (count, j) =>
                  (j === active || years.length === 1) && (
                    <circle key={j} className="dot" cx={x(j)} cy={y(count)} r={5} fill={COLORS[i]} />
                  ),
              )}
            </g>
          ))}
          {!hasData && (
            <text x={width / 2} y={HEIGHT / 2} textAnchor="middle">
              {trend ? "These words do not appear literally in the articles" : "Search to see how words evolve"}
            </text>
          )}
        </svg>
        {active !== null && (
          <div
            className="tooltip"
            role="status"
            style={x(active) > width / 2 ? { right: width - x(active) + 12 } : { left: x(active) + 12 }}
          >
            <span className="muted">{years[active]}</span>
            {series.map((s, i) => (
              <span key={s.word}>
                <span className="key" style={{ background: COLORS[i] }} />
                <strong>{s.counts[active]}</strong> {s.word}
              </span>
            ))}
          </div>
        )}
      </div>
      {hasData && (
        <details className="data-table">
          <summary>View as table</summary>
          <div>
            <table>
              <thead>
                <tr>
                  <th scope="col">Year</th>
                  {series.map((s) => (
                    <th key={s.word} scope="col">
                      {s.word}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {years.map((year, i) => (
                  <tr key={year}>
                    <th scope="row">{year}</th>
                    {series.map((s) => (
                      <td key={s.word}>{s.counts[i]}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
    </figure>
  );
}
