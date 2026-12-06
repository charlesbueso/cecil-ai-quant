"use client";

import { BellRing, Check, Ban } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import type { Idea } from "@/lib/api";
import { useMoney } from "@/lib/money";
import { useApp } from "../AppProvider";
import { IDEAS } from "./copy";
import { useIdeas } from "./useIdeas";

/** A recommendation from Cecil, as a card the user can follow. */
export function PlanCard({ plan }: { plan: Idea }) {
  const { lang } = useApp();
  const c = IDEAS[lang];
  const money = useMoney();
  const { followedRecIds, follow } = useIdeas();
  const [busy, setBusy] = useState(false);
  const avoid = plan.action === "avoid";
  const followed = followedRecIds.includes(plan.id);
  const pct = (v: number | null) => (v ? `${((v / plan.entry - 1) * 100).toFixed(1).replace("-", "−")}%` : "");

  return (
    <article className="card @container overflow-hidden">
      <header
        className={`flex items-center justify-between gap-3 border-b-2 border-line px-4 py-2.5 text-[#1b1714] ${
          avoid ? "bg-[#f7c6b8]" : "bg-yellow"
        }`}
      >
        <span className="flex items-center gap-2">
          <span className="font-display text-2xl font-black">{plan.ticker}</span>
          <span className="rounded-md border-2 border-[#1b1714] bg-[#fbf6e8] px-1.5 text-xs font-black tracking-wide uppercase">
            {avoid ? c.avoid : c.buy}
          </span>
        </span>
        {plan.conviction ? (
          <span className="flex items-center gap-1 text-xs font-bold" title={c.conviction[plan.conviction]}>
            {[0, 1, 2].map((i) => (
              <span
                key={i}
                className={`h-2.5 w-2.5 rounded-full border-2 border-[#1b1714] ${
                  i < { low: 1, medium: 2, high: 3 }[plan.conviction!] ? "bg-[#1b1714]" : ""
                }`}
              />
            ))}
          </span>
        ) : null}
      </header>
      <div className="space-y-3 p-4">
        {plan.thesis ? <p className="font-semibold">{plan.thesis}</p> : null}
        {avoid ? (
          <p className="flex items-center gap-2 text-sm text-muted">
            <Ban size={16} /> {money.main(plan.entry)}
            {money.mxn ? <span className="text-xs">({money.usdNote(plan.entry)})</span> : null}
          </p>
        ) : (
          <>
            <dl className="grid grid-cols-1 gap-1.5 text-sm @[22rem]:grid-cols-3">
              {(
                [
                  [c.entry, plan.entry, ""],
                  [c.target, plan.target, pct(plan.target)],
                  [c.stop, plan.stop, pct(plan.stop)],
                ] as [string, number | null, string][]
              ).map(([k, v, p]) =>
                v ? (
                  <div key={k} className="flex items-baseline justify-between gap-2 rounded-lg bg-surface-2 px-2.5 py-1.5 @[22rem]:block">
                    <dt className="text-xs text-muted">
                      {k} {p ? <b className={k === c.stop ? "text-bad" : "text-good"}>{p}</b> : null}
                    </dt>
                    <dd className="text-right @[22rem]:text-left">
                      <span className="block font-bold tabular-nums">{money.main(v)}</span>
                      {money.mxn ? <span className="block text-xs text-muted tabular-nums">{money.usdNote(v)}</span> : null}
                    </dd>
                  </div>
                ) : null,
              )}
            </dl>
            <p className="text-xs text-muted">
              {c.horizon(plan.horizon_days)}
              {plan.win_pct !== null ? <> · {c.odds(plan.win_pct)}</> : null}
            </p>
            {followed ? (
              <Link href="/ideas/" className="btn btn-quiet w-full text-sm">
                <Check size={16} /> {c.following}
              </Link>
            ) : (
              <button
                className="btn btn-primary w-full text-sm"
                disabled={busy}
                onClick={async () => {
                  setBusy(true);
                  await follow({ rec_id: plan.id, source: "chat" });
                  setBusy(false);
                }}
              >
                <BellRing size={16} /> {c.follow}
              </button>
            )}
          </>
        )}
      </div>
    </article>
  );
}
