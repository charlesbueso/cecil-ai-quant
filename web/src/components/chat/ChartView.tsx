"use client";

import { useEffect, useRef, useState } from "react";
import type { ChartSpec } from "@/lib/api";

const SERIES_VARS = ["--series-1", "--series-2", "--series-3", "--series-4", "--series-5"];

function cssVar(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

/** Interactive chart (TradingView Lightweight Charts) from a backend chart spec. */
export function ChartView({ spec }: { spec: ChartSpec }) {
  const ref = useRef<HTMLDivElement>(null);
  const [colors] = useState(() => SERIES_VARS.map(cssVar));

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    let disposed = false;
    let cleanup = () => {};

    (async () => {
      const lc = await import("lightweight-charts");
      if (disposed) return;
      const ink = cssVar("--muted");
      const grid = cssVar("--chart-grid");
      const chart = lc.createChart(el, {
        autoSize: true,
        layout: {
          background: { type: lc.ColorType.Solid, color: "transparent" },
          textColor: ink,
          fontFamily: getComputedStyle(document.body).fontFamily,
          attributionLogo: false,
        },
        grid: { vertLines: { visible: false }, horzLines: { color: grid, style: lc.LineStyle.Dotted } },
        rightPriceScale: { borderVisible: false },
        timeScale: { borderVisible: false, fixLeftEdge: true, fixRightEdge: true },
        crosshair: { mode: lc.CrosshairMode.Magnet },
        handleScroll: { vertTouchDrag: false },
      });

      const pct = spec.unit === "%";
      const priceFormat = pct
        ? { type: "custom" as const, formatter: (p: number) => `${p.toFixed(1)}%`, minMove: 0.01 }
        : { type: "price" as const, precision: 2, minMove: 0.01 };

      spec.series.forEach((s, i) => {
        const color = colors[i % colors.length];
        if (s.type === "candles") {
          const series = chart.addSeries(lc.CandlestickSeries, {
            upColor: cssVar("--good"),
            downColor: cssVar("--bad"),
            wickUpColor: cssVar("--line"),
            wickDownColor: cssVar("--line"),
            borderVisible: true,
            borderUpColor: cssVar("--line"),
            borderDownColor: cssVar("--line"),
            priceFormat,
          });
          series.setData(
            s.data.map((d) => ({
              time: d.time,
              open: d.open!,
              high: d.high!,
              low: d.low!,
              close: d.close!,
            })),
          );
          for (const lv of spec.levels) {
            series.createPriceLine({
              price: lv.price,
              color: cssVar(lv.tone === "good" ? "--good" : lv.tone === "bad" ? "--bad" : "--neutral"),
              lineWidth: 1,
              lineStyle: lc.LineStyle.Dashed,
              axisLabelVisible: true,
              title: lv.label,
            });
          }
        } else {
          const series = chart.addSeries(lc.LineSeries, {
            color,
            lineWidth: 3,
            priceFormat,
            lastValueVisible: true,
            priceLineVisible: false,
          });
          series.setData(s.data.map((d) => ({ time: d.time, value: d.value! })));
          if (pct && i === 0) {
            series.createPriceLine({
              price: 0,
              color: grid,
              lineWidth: 1,
              lineStyle: lc.LineStyle.Solid,
              axisLabelVisible: false,
            });
          }
        }
      });
      chart.timeScale().fitContent();
      cleanup = () => chart.remove();
    })();

    return () => {
      disposed = true;
      cleanup();
    };
  }, [spec, colors]);

  const main = spec.series[0];
  const first = main?.data[0];
  const last = main?.data[main.data.length - 1];
  const change =
    spec.kind === "price" && first?.close && last?.close
      ? (last.close / first.close - 1) * 100
      : null;

  return (
    <figure className="card overflow-hidden p-4">
      <figcaption className="mb-3 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <span className="font-display text-lg font-black">{spec.title}</span>
        {spec.kind === "compare" ? (
          <span className="flex flex-wrap gap-3 text-sm">
            {spec.series.map((s, i) => (
              <span key={s.name} className="flex items-center gap-1.5">
                <span
                  className="h-3 w-3 rounded-full border-2 border-line"
                  style={{ background: colors[i % colors.length] }}
                />
                {s.name}
              </span>
            ))}
          </span>
        ) : last?.close ? (
          <span className="flex items-center gap-2 text-sm font-bold tabular-nums">
            {last.close.toFixed(2)}
            {change !== null ? (
              <span
                className={`rounded-md border-2 border-line px-1.5 text-[#1b1714] ${
                  change >= 0 ? "bg-[#9fd9b0]" : "bg-[#f7c6b8]"
                }`}
              >
                {change >= 0 ? "+" : ""}
                {change.toFixed(1)}%
              </span>
            ) : null}
          </span>
        ) : null}
      </figcaption>
      <div ref={ref} className="h-64 w-full sm:h-72 2xl:h-96" />
    </figure>
  );
}
