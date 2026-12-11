"use client";

import { ArrowDownRight, ArrowUpRight, ExternalLink, MessageCircle, Sparkles } from "lucide-react";
import type { Headline, Mover, PulseItem, Setup, TodaySetups } from "@/lib/api";
import { timeAgo } from "@/lib/i18n";
import { useMoney } from "@/lib/money";
import { useDark } from "@/lib/useDark";
import { useApp } from "../AppProvider";
import { Landscape } from "../Landscape";
import { Logo } from "../Logo";
import { BellRing, Check } from "lucide-react";
import { IdeaProgress } from "../ideas/IdeaProgress";
import { useIdeas } from "../ideas/useIdeas";
import { backtestLine, strategyCopy } from "./strategies";
import { useToday } from "./useToday";

const STAMP_COLORS = ["bg-yellow", "bg-pink", "bg-sky"];

/** Home screen of a new conversation. Phones: one column. Wide screens: two columns. */
export function Today({ onAsk }: { onAsk: (text: string) => void }) {
  const { t, me, lang } = useApp();
  const dark = useDark();
  const data = useToday();

  return (
    <div className="animate-rise space-y-7 pt-1 sm:pt-[3vh] [@media(max-height:500px)]:pt-0">
      {/* Greeting + Facundo's tip */}
      <section className="card overflow-hidden xl:flex">
        <div className="relative h-[clamp(6rem,18dvh,11rem)] border-b-[3px] border-line xl:h-auto xl:w-[42%] xl:shrink-0 xl:border-r-[3px] xl:border-b-0 [@media(max-height:500px)]:hidden">
          <Landscape variant={dark ? "night" : "day"} focusY={560} className="absolute inset-0 h-full w-full" />
        </div>
        <div className="relative px-5 pb-5 sm:px-7 sm:pb-6 xl:flex xl:flex-1 xl:items-center xl:gap-6 xl:py-6">
          <span className="absolute -top-10 left-5 animate-bob sm:-top-12 sm:left-7 xl:static xl:shrink-0 [@media(max-height:500px)]:static [@media(max-height:500px)]:mt-4 [@media(max-height:500px)]:inline-block">
            <Logo size={96} className="h-20 w-20 drop-shadow-[3px_3px_0_var(--line)] sm:h-24 sm:w-24 [@media(max-height:500px)]:h-12 [@media(max-height:500px)]:w-12" />
          </span>
          <div className="min-w-0 flex-1">
            <h1 className="pt-12 font-display text-[clamp(1.6rem,5.5vw,2.25rem)] leading-tight font-black tracking-tight sm:pt-14 xl:pt-0 [@media(max-height:500px)]:pt-2">
              {t.greeting(me?.display_name ?? "")}
            </h1>
            {data?.tip ? (
              <div className="relative mt-4 rounded-2xl rounded-tl-sm border-2 border-line bg-yellow px-4 py-3 text-[#1b1714] shadow-[3px_3px_0_var(--line)]">
                <p className="kicker mb-1 opacity-70">{t.facundoSays}</p>
                <p className="font-display text-lg leading-snug font-bold">“{data.tip}”</p>
              </div>
            ) : (
              <p className="mt-2 max-w-xl text-muted">{t.greetingSub}</p>
            )}
          </div>
        </div>
      </section>

      {!data?.ready ? (
        <p className="flex items-center gap-2 text-muted">
          <Sparkles size={16} className="animate-pulse" /> {t.warming}
        </p>
      ) : (
        <div className="space-y-7 xl:grid xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)] xl:gap-7 xl:space-y-0">
          <div className="min-w-0 space-y-7">
            {data.setups?.items.length ? (
              <Ideas setups={data.setups} onAsk={onAsk} />
            ) : null}
            {data.news.length ? <News items={data.news} onAsk={onAsk} /> : null}
          </div>
          <div className="min-w-0 space-y-7">
            <Pulse items={data.pulse} onAsk={onAsk} />
            <Movers up={data.movers.up} down={data.movers.down} onAsk={onAsk} />
          </div>
        </div>
      )}

      <section>
        <SectionTitle>{t.orAsk}</SectionTitle>
        <div className="grid gap-3 sm:grid-cols-2 2xl:grid-cols-4">
          {t.suggestions.map((s, i) => (
            <button
              key={s}
              onClick={() => onAsk(s)}
              className={`btn justify-start px-4 py-3 text-left text-[0.95rem] leading-snug font-semibold text-[#1b1714] ${
                ["bg-pink", "bg-yellow", "bg-sky", "bg-peach"][i % 4]
              }`}
            >
              {s}
            </button>
          ))}
        </div>
      </section>

      {data?.updated_at ? (
        <p className="text-center text-xs text-muted">{t.updated(timeAgo(data.updated_at, lang))}</p>
      ) : null}
    </div>
  );
}

export function SectionTitle({
  children,
  sub,
  small = false,
}: {
  children: React.ReactNode;
  sub?: string;
  small?: boolean;
}) {
  return (
    <div className={small ? "mb-2" : "mb-3"}>
      <h2 className={`font-display font-black tracking-tight ${small ? "text-lg" : "text-2xl"}`}>{children}</h2>
      {sub ? <p className="text-sm text-muted">{sub}</p> : null}
    </div>
  );
}

// ── Market pulse ─────────────────────────────────────────────────────

function fmtValue(p: PulseItem, lang: string, money: (usd: number) => string): string {
  const n = new Intl.NumberFormat(lang, { maximumFractionDigits: p.last < 100 ? 2 : 0 });
  if (p.symbol === "^TNX") return `${p.last.toFixed(2)}%`;
  if (p.symbol === "MXN=X") return `$${p.last.toFixed(2)}`;
  if (p.symbol === "BTC-USD" || p.symbol === "GC=F") return money(p.last);
  return n.format(p.last);
}

export function Pct({ v, className = "" }: { v: number; className?: string }) {
  const up = v >= 0;
  return (
    <span
      className={`inline-flex items-center rounded-md border-2 border-line px-1.5 text-xs font-bold tabular-nums text-[#1b1714] ${
        up ? "bg-[#9fd9b0]" : "bg-[#f7c6b8]"
      } ${className}`}
    >
      {up ? "+" : ""}
      {v.toFixed(2)}%
    </span>
  );
}

function Spark({ values, up, className = "h-8" }: { values: number[]; up: boolean; className?: string }) {
  if (values.length < 2) return null;
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || 1;
  const pts = values
    .map((v, i) => `${((i / (values.length - 1)) * 100).toFixed(1)},${(28 - ((v - min) / span) * 24 - 2).toFixed(1)}`)
    .join(" ");
  return (
    <svg viewBox="0 0 100 28" preserveAspectRatio="none" className={`w-full ${className}`} aria-hidden>
      <polyline
        points={pts}
        fill="none"
        stroke={up ? "var(--good)" : "var(--bad)"}
        strokeWidth="2.5"
        strokeLinejoin="round"
        strokeLinecap="round"
        vectorEffect="non-scaling-stroke"
      />
    </svg>
  );
}

export function Pulse({
  items,
  onAsk,
  compact = false,
}: {
  items: PulseItem[];
  onAsk: (q: string) => void;
  compact?: boolean;
}) {
  const { t, lang } = useApp();
  const money = useMoney();
  if (compact) {
    return (
      <section>
        <SectionTitle small>{t.marketPulse}</SectionTitle>
        <ul className="card divide-y-2 divide-line-soft overflow-hidden">
          {items.map((p) => {
            const label = lang === "es" ? p.label_es : p.label_en;
            return (
              <li key={p.symbol}>
                <button
                  onClick={() => onAsk(t.pulseAsk(label))}
                  className="grid w-full grid-cols-[minmax(0,1fr)_3.5rem_auto] items-center gap-2 px-3 py-2 text-left transition-colors hover:bg-surface-2"
                >
                  <span className="min-w-0">
                    <span className="block truncate text-xs font-bold text-muted">{label}</span>
                    <span className="font-display font-black tabular-nums">{fmtValue(p, lang, money.main)}</span>
                  </span>
                  <Spark values={p.spark} up={p.month_pct >= 0} className="h-6" />
                  <Pct v={p.change_pct} />
                </button>
              </li>
            );
          })}
        </ul>
      </section>
    );
  }
  return (
    <section data-tour="today-pulse">
      <SectionTitle>{t.marketPulse}</SectionTitle>
      {/* swipeable strip on phones, grid on wider screens */}
      <div className="-mx-3 flex snap-x snap-mandatory gap-3 overflow-x-auto px-3 pt-1 pb-3 sm:mx-0 sm:grid sm:grid-cols-2 sm:overflow-visible sm:px-0 md:grid-cols-4 xl:grid-cols-2 2xl:grid-cols-4">
        {items.map((p) => {
          const label = lang === "es" ? p.label_es : p.label_en;
          return (
            <button
              key={p.symbol}
              onClick={() => onAsk(t.pulseAsk(label))}
              className="card w-40 shrink-0 snap-start p-3 text-left transition-transform hover:-translate-y-0.5 sm:w-auto"
            >
              <p className="truncate text-xs font-bold tracking-wide text-muted uppercase">{label}</p>
              <p className="mt-1 font-display text-xl font-black tabular-nums">{fmtValue(p, lang, money.main)}</p>
              <Pct v={p.change_pct} className="mt-1" />
              <Spark values={p.spark} up={p.month_pct >= 0} />
            </button>
          );
        })}
      </div>
    </section>
  );
}

// ── Today's ideas ────────────────────────────────────────────────────

export function Ideas({
  setups,
  onAsk,
  compact = false,
}: {
  setups: TodaySetups;
  onAsk: (q: string) => void;
  compact?: boolean;
}) {
  const { t, lang } = useApp();
  const money = useMoney();
  const { ideas, follow } = useIdeas();
  const copy = strategyCopy(lang);
  const st = copy[setups.strategy];
  const items = setups.items;
  const isFollowed = (tk: string) => ideas.some((i) => i.status === "open" && i.ticker === tk);
  const followSetup = (s: Setup) =>
    void follow({
      ticker: s.ticker,
      entry: s.entry,
      target: s.target,
      stop: s.stop,
      horizon_days: s.days,
      win_pct: s.win_pct,
      source: `today:${setups.strategy}`,
    });
  const ask = (s: Setup) => onAsk(t.planAsk(s.ticker, s.up_pct, s.down_pct, s.days, st.name));
  const followLabel = lang === "es" ? "Seguir" : "Follow";
  const followingLabel = lang === "es" ? "Siguiendo" : "Following";
  const experimental = setups.experimental ? (
    <span className="rounded-full border-2 border-line bg-pink px-2 py-0.5 text-[0.65rem] font-black tracking-wide text-[#1b1714] uppercase">
      {t.experimental}
    </span>
  ) : null;
  const isStreak = setups.strategy === "streak";
  if (compact) {
    return (
      <section>
        <SectionTitle small>{t.todaysIdeas}</SectionTitle>
        <p className="-mt-1.5 mb-2 flex flex-wrap items-center gap-1.5 text-xs text-muted">
          <span className="font-bold text-ink">{st.name}</span> {experimental}
        </p>
        <ul className="space-y-2">
          {items.map((s, i) => (
            <li key={s.ticker}>
              <button
                onClick={() => ask(s)}
                className="card flex w-full items-center gap-3 p-2.5 text-left transition-transform hover:-translate-y-0.5"
              >
                <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-lg border-2 border-line font-black text-[#1b1714] ${STAMP_COLORS[i % 3]}`}>
                  {i + 1}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="font-display text-lg font-black">{s.ticker}</span>
                  <span className="block truncate text-xs text-muted tabular-nums">
                    {money.main(s.entry)} → {money.main(s.target)} · stop {money.main(s.stop)}
                  </span>
                </span>
                <span className="max-w-[40%] text-right text-xs font-bold tabular-nums">{st.signal(s)}</span>
              </button>
            </li>
          ))}
        </ul>
      </section>
    );
  }
  return (
    <section data-tour="today-ideas">
      <SectionTitle>{t.todaysIdeas}</SectionTitle>
      <div className="-mt-1.5 mb-3 space-y-1.5">
        <p className="flex flex-wrap items-center gap-2">
          <span className="font-display text-lg font-black">{st.name}</span>
          {experimental}
        </p>
        <p className="text-sm text-muted">{st.why}</p>
        <p className="text-xs text-muted">{backtestLine(setups, lang)}</p>
        <p className="flex flex-wrap items-center gap-1.5 text-xs text-muted">
          {t.nextStrategies}
          {setups.rotation.slice(1).map((id) => (
            <span key={id} className="rounded-full border border-line px-2 py-0.5">
              {copy[id].short}
            </span>
          ))}
        </p>
      </div>
      <div className="grid gap-4 sm:grid-cols-3">
        {items.map((s, i) => (
          <article key={s.ticker} className="card @container overflow-hidden">
            <div className={`flex items-center justify-between border-b-2 border-line px-4 py-2 text-[#1b1714] ${STAMP_COLORS[i % 3]}`}>
              <span className="grid h-7 w-7 place-items-center rounded-full border-2 border-[#1b1714] bg-[#fbf6e8] text-sm font-black">
                {i + 1}
              </span>
              <span className="font-display text-2xl font-black">{s.ticker}</span>
            </div>
            <div className="space-y-3 p-4">
              <div>
                {isStreak ? (
                  <>
                    <p className="font-display text-4xl leading-none font-black tabular-nums">{Math.round(s.win_pct)}%</p>
                    <p className="mt-1 text-xs text-muted">{t.oddsLong(s.up_pct, s.down_pct)}</p>
                  </>
                ) : (
                  <>
                    <p className="font-display text-2xl leading-tight font-black tabular-nums">{st.signal(s)}</p>
                    <p className="mt-1 text-xs text-muted tabular-nums">{t.planLine(s.up_pct, s.down_pct, s.days)}</p>
                  </>
                )}
                {s.name ? <p className="mt-0.5 truncate text-xs text-muted">{s.name}</p> : null}
              </div>
              <dl className="grid grid-cols-1 gap-1 text-xs @[17rem]:grid-cols-3 @[17rem]:text-center">
                {[
                  [t.entry, s.entry],
                  [t.target, s.target],
                  [t.stop, s.stop],
                ].map(([k, v]) => (
                  <div
                    key={String(k)}
                    className="flex min-w-0 items-baseline justify-between gap-2 rounded-lg bg-surface-2 px-2 py-1.5 @[17rem]:block @[17rem]:px-1"
                  >
                    <dt className="text-muted">{k}</dt>
                    <dd className="min-w-0 text-right @[17rem]:text-center">
                      <span className="block truncate font-bold tabular-nums">{money.main(Number(v))}</span>
                      {money.mxn ? (
                        <span className="block truncate text-[0.65rem] text-muted tabular-nums">{money.usdNote(Number(v))}</span>
                      ) : null}
                    </dd>
                  </div>
                ))}
              </dl>
              <div className="grid grid-cols-[1fr_auto] gap-2">
                <button className="btn btn-primary text-sm" onClick={() => ask(s)}>
                  {t.seePlan}
                </button>
                {isFollowed(s.ticker) ? (
                  <span className="btn btn-quiet px-3 text-sm" title={followingLabel}>
                    <Check size={16} />
                  </span>
                ) : (
                  <button className="btn btn-yellow px-3 text-sm" onClick={() => followSetup(s)} aria-label={`${followLabel} ${s.ticker}`}>
                    <BellRing size={16} /> <span className="hidden @[15rem]:inline">{followLabel}</span>
                  </button>
                )}
              </div>
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}

// ── Movers ───────────────────────────────────────────────────────────

export function Movers({
  up,
  down,
  onAsk,
  compact = false,
}: {
  up: Mover[];
  down: Mover[];
  onAsk: (q: string) => void;
  compact?: boolean;
}) {
  const { t } = useApp();
  const money = useMoney();
  const col = (list: Mover[], isUp: boolean) => (
    <div className={`card ${compact ? "p-2.5" : "p-4"}`}>
      <p className={`flex items-center gap-1.5 text-sm font-bold ${compact ? "mb-1.5 px-1" : "mb-3"}`}>
        {isUp ? <ArrowUpRight size={16} className="text-good" /> : <ArrowDownRight size={16} className="text-bad" />}
        {isUp ? t.gainers : t.losers}
      </p>
      <ul className="space-y-0.5">
        {list.map((m) => (
          <li key={m.ticker}>
            <button
              onClick={() => onAsk(t.moverAsk(m.ticker, isUp))}
              className={`flex w-full items-center justify-between gap-2 rounded-lg px-2 transition-colors hover:bg-surface-2 ${
                compact ? "py-1" : "touch-target py-1.5"
              }`}
            >
              <span className={`font-display font-black ${compact ? "text-base" : "text-lg"}`}>{m.ticker}</span>
              <span className="flex items-center gap-2">
                {compact ? null : <span className="text-sm text-muted tabular-nums">{money.main(m.last)}</span>}
                <Pct v={m.change_pct} />
              </span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
  return (
    <section>
      <SectionTitle small={compact}>{t.whatMoved}</SectionTitle>
      <div className={`grid gap-3 ${compact ? "grid-cols-1" : "gap-4 sm:grid-cols-2"}`}>
        {col(up, true)}
        {col(down, false)}
      </div>
    </section>
  );
}

// ── News ─────────────────────────────────────────────────────────────

function News({ items, onAsk }: { items: Headline[]; onAsk: (q: string) => void }) {
  const { t, lang } = useApp();
  return (
    <section>
      <SectionTitle>{t.headlines}</SectionTitle>
      <ul className="card divide-y-2 divide-line-soft overflow-hidden">
        {items.map((n) => (
          <li key={n.url} className="p-4">
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted">
              {n.ticker ? <span className="chip py-0 text-[0.7rem]">{n.ticker}</span> : null}
              <span className="font-semibold">{n.publisher}</span>
              {n.published ? <span>· {timeAgo(String(n.published), lang)}</span> : null}
            </div>
            <a
              href={n.url}
              target="_blank"
              rel="noopener noreferrer"
              className="mt-1 flex items-start gap-1.5 py-1 font-semibold leading-snug hover:underline"
            >
              <span>{n.title}</span>
              <ExternalLink size={13} className="mt-1 shrink-0 text-muted" />
            </a>
            <button
              onClick={() => onAsk(t.newsAsk(n.title))}
              className="touch-target mt-1 inline-flex items-center gap-1.5 text-sm font-bold text-accent hover:underline"
            >
              <MessageCircle size={14} /> {t.explain}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Right-hand market rail shown next to a conversation on very wide screens. */
function MyIdeasRail() {
  const { lang } = useApp();
  const money = useMoney();
  const { ideas } = useIdeas();
  const open = ideas.filter((i) => i.status === "open");
  if (!open.length) return null;
  return (
    <section>
      <SectionTitle small>{lang === "es" ? "Tus ideas" : "Your ideas"}</SectionTitle>
      <ul className="space-y-2">
        {open.slice(0, 6).map((i) => (
          <li key={i.id}>
            <a href={`/ideas/?id=${i.id}`} className="card block p-2.5 transition-transform hover:-translate-y-0.5">
              <span className="flex items-baseline justify-between gap-2">
                <span className="font-display text-lg font-black">{i.ticker}</span>
                <span className={`text-sm font-bold tabular-nums ${(i.return_pct ?? 0) >= 0 ? "text-good" : "text-bad"}`}>
                  {i.return_pct === null ? "-" : `${i.return_pct > 0 ? "+" : ""}${i.return_pct.toFixed(1)}%`}
                </span>
              </span>
              <IdeaProgress idea={i} compact />
              <span className="block text-xs text-muted tabular-nums">{money.main(i.last_price ?? i.entry)}</span>
            </a>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function MarketRail({ onAsk }: { onAsk: (text: string) => void }) {
  const data = useToday();
  if (!data?.ready) return null;
  return (
    <div className="space-y-6 p-4">
      <MyIdeasRail />
      <Pulse items={data.pulse} onAsk={onAsk} compact />
      {data.setups?.items.length ? (
        <Ideas setups={data.setups} onAsk={onAsk} compact />
      ) : null}
      <Movers up={data.movers.up} down={data.movers.down} onAsk={onAsk} compact />
    </div>
  );
}
