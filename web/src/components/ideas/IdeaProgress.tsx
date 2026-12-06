"use client";

import type { Idea } from "@/lib/api";

/** A track from stop (left) to target (right) with the entry and the current price marked. */
export function IdeaProgress({ idea, compact = false }: { idea: Idea; compact?: boolean }) {
  const { stop, target, entry } = idea;
  if (!stop || !target) return null;
  const now = idea.close_price ?? idea.last_price ?? entry;
  const span = target - stop;
  const pos = (v: number) => Math.min(100, Math.max(0, ((v - stop) / span) * 100));
  const up = now >= entry;
  return (
    <div className={compact ? "py-1" : "py-2"} aria-hidden>
      <div className={`relative ${compact ? "h-2.5" : "h-3.5"} rounded-full border-2 border-line bg-surface-2`}>
        {/* filled from entry to now */}
        <span
          className={`absolute inset-y-0 ${up ? "bg-grass" : "bg-red"}`}
          style={{ left: `${Math.min(pos(entry), pos(now))}%`, width: `${Math.abs(pos(now) - pos(entry))}%` }}
        />
        {/* entry tick */}
        <span className="absolute -inset-y-1 w-0.5 bg-line" style={{ left: `${pos(entry)}%` }} />
        {/* current price */}
        <span
          className={`absolute top-1/2 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-line ${
            compact ? "h-3.5 w-3.5" : "h-5 w-5"
          } ${up ? "bg-[#9fd9b0]" : "bg-[#f7c6b8]"}`}
          style={{ left: `${pos(now)}%` }}
        />
      </div>
    </div>
  );
}
