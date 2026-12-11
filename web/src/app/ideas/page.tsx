"use client";

import { BellOff, MessageCircle, Target } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { PushPrompt } from "@/components/account/AppAndNotifications";
import { AlertsSection } from "@/components/alerts/AlertsSection";
import { useAlerts } from "@/components/alerts/useAlerts";
import { useApp } from "@/components/AppProvider";
import { IDEAS } from "@/components/ideas/copy";
import { IdeaProgress } from "@/components/ideas/IdeaProgress";
import { useIdeas } from "@/components/ideas/useIdeas";
import { Shell } from "@/components/Shell";
import { sourceName } from "@/components/today/strategies";
import { api, type Idea, type IdeaStats } from "@/lib/api";
import { timeAgo } from "@/lib/i18n";
import { useMoney } from "@/lib/money";

export default function IdeasPage() {
  return (
    <Shell>
      <IdeasView />
    </Shell>
  );
}

const pct = (v: number | null | undefined) =>
  v === null || v === undefined ? "-" : `${v > 0 ? "+" : ""}${v.toFixed(1)}%`;

function IdeasView() {
  const { lang, handleError } = useApp();
  const c = IDEAS[lang];
  const { ideas, stats, loaded } = useIdeas();
  const params = useSearchParams();
  const focus = Number(params.get("id")) || null;
  const alertFocus = Number(params.get("alert")) || null;
  const { alerts } = useAlerts();
  const [record, setRecord] = useState<Awaited<ReturnType<typeof api.trackRecord>> | null>(null);

  useEffect(() => {
    document.title = `${c.title} · Cecil`;
    api.trackRecord().then(setRecord).catch(handleError);
  }, [c.title, handleError]);

  useEffect(() => {
    if (focus) document.getElementById(`idea-${focus}`)?.scrollIntoView({ block: "center" });
  }, [focus, loaded]);

  const open = ideas.filter((i) => i.status === "open");
  const closed = ideas.filter((i) => i.status !== "open");

  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto w-full max-w-6xl space-y-8 px-4 py-8 sm:px-6 sm:py-10 min-[1900px]:max-w-[1500px]">
        <header>
          <h1 className="font-display text-4xl font-black tracking-tight">{c.title}</h1>
          <p className="mt-1 text-muted">{c.sub}</p>
        </header>

        {stats?.open || alerts.some((a) => a.status === "active") ? <PushPrompt /> : null}

        {stats && (stats.open || stats.closed) ? <StatTiles stats={stats} label={c.yourRecord} /> : null}

        {!loaded ? (
          <div className="h-40 animate-pulse rounded-2xl bg-surface-2" />
        ) : open.length === 0 && closed.length === 0 ? (
          <section className="card flex flex-col items-center gap-4 p-8 text-center">
            <span className="grid h-14 w-14 place-items-center rounded-full border-2 border-line bg-yellow text-[#1b1714]">
              <Target size={26} />
            </span>
            <h2 className="font-display text-2xl font-black">{c.emptyTitle}</h2>
            <p className="max-w-md text-muted">{c.emptyBody}</p>
            <Link href="/chat/" className="btn btn-primary">
              {c.goToday}
            </Link>
          </section>
        ) : (
          <>
            {open.length ? (
              <section>
                <h2 className="mb-3 font-display text-2xl font-black">
                  {c.open} <span className="text-muted">({open.length})</span>
                </h2>
                <div className="grid gap-4 md:grid-cols-2 2xl:grid-cols-3">
                  {open.map((i) => (
                    <IdeaCard key={i.id} idea={i} focused={focus === i.id} />
                  ))}
                </div>
              </section>
            ) : null}
            {closed.length ? (
              <section>
                <h2 className="mb-3 font-display text-2xl font-black">{c.closed}</h2>
                <div className="grid gap-4 md:grid-cols-2 2xl:grid-cols-3">
                  {closed.map((i) => (
                    <IdeaCard key={i.id} idea={i} focused={focus === i.id} />
                  ))}
                </div>
              </section>
            ) : null}
          </>
        )}

        <AlertsSection focus={alertFocus} />

        <section className="card space-y-4 p-5 sm:p-6">
          <div>
            <h2 className="font-display text-2xl font-black">{c.record}</h2>
            <p className="text-sm text-muted">{c.recordSub}</p>
          </div>
          {record && record.stats.closed ? (
            <>
              <StatTiles stats={record.stats} label={c.picks} />
              <div className="space-y-1.5 text-sm text-muted">
                {record.stats.expected_target_pct !== null ? (
                  <p className="font-bold text-ink">
                    {c.expected(
                      Math.round(record.stats.expected_target_pct),
                      Math.round((record.stats.targets / record.stats.closed) * 100),
                    )}
                  </p>
                ) : null}
                <p>{c.howToRead}</p>
                {record.stats.closed < 30 ? <p className="text-xs">{c.smallSample(record.stats.closed)}</p> : null}
              </div>
              <div className="-mx-5 overflow-x-auto px-5 sm:-mx-6 sm:px-6">
                <table className="w-full text-sm tabular-nums">
                  <thead>
                    <tr className="border-b-2 border-line text-left text-xs tracking-wide text-muted uppercase">
                      <th className="py-2 pr-4">Ticker</th>
                      <th className="py-2 pr-4">{c.result}</th>
                      <th className="py-2 pr-4">%</th>
                      <th className="py-2 pr-4">S&P</th>
                      <th className="py-2"></th>
                    </tr>
                  </thead>
                  <tbody>
                    {record.recent.map((r, k) => (
                      <tr key={k} className="border-b border-line-soft last:border-0">
                        <td className="py-2 pr-4 font-display font-black">{r.ticker}</td>
                        <td className="py-2 pr-4">{c.status[r.status as keyof typeof c.status] ?? r.status}</td>
                        <td className={`py-2 pr-4 font-bold ${(r.return_pct ?? 0) >= 0 ? "text-good" : "text-bad"}`}>{pct(r.return_pct)}</td>
                        <td className="py-2 pr-4 text-muted">{pct(r.spy_return_pct)}</td>
                        <td className="py-2 text-xs text-muted">{r.closed_at ? timeAgo(r.closed_at, lang) : ""}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          ) : (
            <p className="text-muted">{c.recordEmpty}</p>
          )}
        </section>
      </div>
    </div>
  );
}

function StatTiles({ stats, label }: { stats: IdeaStats; label: string }) {
  const { lang } = useApp();
  const c = IDEAS[lang];
  const tiles: [string, string, string?][] = [
    [label, String(stats.open + stats.closed), `${stats.open} ${c.open.toLowerCase()}`],
    [c.winRate, stats.win_rate_pct !== null ? `${Math.round(stats.win_rate_pct)}%` : "-", `🎯 ${stats.targets} · 🛑 ${stats.stops} · ⏱ ${stats.expired}`],
    [c.avgReturn, pct(stats.avg_return_pct)],
    [c.vsSpy, pct(stats.avg_vs_spy_pct)],
  ];
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      {tiles.map(([k, v, sub]) => (
        <div key={k} className="card p-4">
          <p className="text-xs font-bold tracking-wide text-muted uppercase">{k}</p>
          <p className="mt-1 font-display text-3xl leading-none font-black tabular-nums">{v}</p>
          {sub ? <p className="mt-1.5 text-xs text-muted">{sub}</p> : null}
        </div>
      ))}
    </div>
  );
}

function IdeaCard({ idea, focused }: { idea: Idea; focused: boolean }) {
  const { lang } = useApp();
  const c = IDEAS[lang];
  const money = useMoney();
  const router = useRouter();
  const { unfollow } = useIdeas();
  const open = idea.status === "open";
  const ret = idea.return_pct;
  const [now] = useState(() => Date.now());
  const daysLeft = Math.ceil((new Date(idea.expires_at).getTime() - now) / 86400000);
  const strategy = sourceName(idea.source, lang);
  const from = strategy
    ? lang === "es" ? `estrategia "${strategy}"` : `"${strategy}" strategy`
    : idea.source === "chat" || idea.rec_id ? c.fromChat : idea.source === "manual" ? c.fromManual : c.fromToday;

  return (
    <article id={`idea-${idea.id}`} className={`card overflow-hidden ${focused ? "ring-4 ring-yellow" : ""}`}>
      <header className="flex items-start justify-between gap-3 p-4 pb-0">
        <div>
          <p className="font-display text-2xl leading-none font-black">{idea.ticker}</p>
          <p className="mt-1 text-xs text-muted">
            {c.status[idea.status]} · {open ? c.daysLeft(daysLeft) : idea.closed_at ? timeAgo(idea.closed_at, lang) : ""}
          </p>
          <p className="mt-0.5 text-xs text-muted">{from}</p>
        </div>
        <div className="text-right">
          <p className={`font-display text-2xl leading-none font-black tabular-nums ${(ret ?? 0) >= 0 ? "text-good" : "text-bad"}`}>
            {pct(ret)}
          </p>
          <p className="mt-1 text-xs text-muted tabular-nums">
            {c.now}: {money.main(idea.close_price ?? idea.last_price ?? idea.entry)}
          </p>
        </div>
      </header>
      <div className="space-y-2 p-4">
        <IdeaProgress idea={idea} />
        <div className="flex justify-between text-xs tabular-nums">
          <span>
            <span className="text-muted">{c.stop} </span>
            <b className="text-bad">{idea.stop ? money.main(idea.stop) : "-"}</b>
          </span>
          <span>
            <span className="text-muted">{c.entry} </span>
            <b>{money.main(idea.entry)}</b>
          </span>
          <span>
            <span className="text-muted">{c.target} </span>
            <b className="text-good">{idea.target ? money.main(idea.target) : "-"}</b>
          </span>
        </div>
        {idea.spy_return_pct !== null && !open ? (
          <p className="text-xs text-muted">S&P 500: {pct(idea.spy_return_pct)}</p>
        ) : null}
        <div className="flex flex-wrap gap-2 pt-1">
          <button
            className="btn btn-quiet px-3 py-1.5 text-sm"
            onClick={() => router.push(`/chat/?ask=${encodeURIComponent(c.askAbout(idea, from))}`)}
          >
            <MessageCircle size={15} /> {c.ask}
          </button>
          {open ? (
            <button className="btn btn-quiet px-3 py-1.5 text-sm" onClick={() => void unfollow(idea.id)}>
              <BellOff size={15} /> {c.unfollow}
            </button>
          ) : null}
        </div>
      </div>
    </article>
  );
}
