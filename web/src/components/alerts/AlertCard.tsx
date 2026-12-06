"use client";

import { BellOff, MessageCircle, Newspaper, TrendingDown, TrendingUp, X } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import type { Alert } from "@/lib/api";
import { timeAgo } from "@/lib/i18n";
import { useMoney } from "@/lib/money";
import { useApp } from "../AppProvider";
import { ALERTS } from "./copy";
import { liveAlert, useAlerts } from "./useAlerts";

const HEAD = { above: "bg-[#9fd9b0]", below: "bg-[#f7c6b8]", news: "bg-sky" } as const;
const ICON = { above: TrendingUp, below: TrendingDown, news: Newspaper } as const;

/** Price in the alert's own currency, plus a peso estimate for USD levels when the user thinks in pesos. */
function useLevel() {
  const { lang } = useApp();
  const money = useMoney();
  const locale = lang === "es" ? "es-MX" : "en-US";
  const num = (v: number) =>
    new Intl.NumberFormat(locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(v);
  return (v: number, ccy: Alert["currency"]) => ({
    main: ccy === "MXN" ? `$${num(v)} MXN` : `$${num(v)}`,
    note: ccy === "USD" && money.mxn && money.fx ? `≈ $${Math.round(v * money.fx).toLocaleString(locale)} MXN` : "",
  });
}

/**
 * A price or news alert. `compact` is the chat version (links to the list);
 * the Ideas page shows the full card with "ask Cecil" once it fires.
 */
export function AlertCard({ alert, compact, focused }: { alert: Alert; compact?: boolean; focused?: boolean }) {
  const { lang } = useApp();
  const c = ALERTS[lang];
  const router = useRouter();
  const store = useAlerts();
  const a = compact ? liveAlert(alert, store) : alert;
  const known = store.alerts.some((x) => x.id === alert.id);
  const { reload } = store;
  useEffect(() => {
    if (compact && alert.status === "active" && !known) void reload(); // just created in this chat
  }, [compact, alert.status, known, reload]);
  const level = useLevel();
  const [busy, setBusy] = useState(false);
  const Icon = ICON[a.kind];
  const active = a.status === "active";
  const now = a.last_price ?? a.ref_price;
  const lvl = a.price !== null ? level(a.price, a.currency) : null;
  const away =
    active && a.price !== null && now
      ? Math.abs((a.kind === "above" ? a.price - now : now - a.price) / now) * 100
      : null;
  const locale = lang === "es" ? "es-MX" : "en-US";
  const ends = new Date(a.expires_at).toLocaleDateString(locale, { day: "numeric", month: "short" });
  const askText =
    a.kind === "news" ? c.askNews(a.ticker) : c.askEntry(a.ticker, level(a.trigger_price ?? a.price ?? 0, a.currency).main);

  return (
    <article
      id={`alert-${a.id}`}
      className={`card overflow-hidden ${active ? "" : "opacity-80"} ${focused ? "ring-4 ring-yellow" : ""}`}
    >
      <header className={`flex items-center justify-between gap-3 border-b-2 border-line px-4 py-2 text-[#1b1714] ${HEAD[a.kind]}`}>
        <span className="flex min-w-0 items-center gap-2">
          <Icon size={18} className="shrink-0" />
          <span className="truncate font-display text-xl font-black">{a.ticker}</span>
          <span className="rounded-md border-2 border-[#1b1714] bg-[#fbf6e8] px-1.5 text-xs font-black tracking-wide uppercase">
            {c.badge[a.kind]}
          </span>
        </span>
        <span className="shrink-0 text-xs font-bold">{c.status[a.status]}</span>
      </header>

      <div className="space-y-2 p-4">
        {lvl ? (
          <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
            <p>
              <span className="text-sm text-muted">{c.kind[a.kind]} </span>
              <b className="font-display text-2xl font-black tabular-nums">{lvl.main}</b>
              {lvl.note ? <span className="ml-1.5 text-xs text-muted tabular-nums">{lvl.note}</span> : null}
            </p>
            {now && active ? (
              <p className="text-sm text-muted tabular-nums">
                {c.now}: <b className="text-ink">{level(now, a.currency).main}</b>
                {away !== null ? <> · {c.away(`${away.toFixed(1)}%`)}</> : null}
              </p>
            ) : null}
          </div>
        ) : (
          <p className="text-sm">{c.newsWatch(a.ticker)}</p>
        )}

        {a.note ? <p className="text-sm font-semibold">“{a.note}”</p> : null}

        <p className="text-xs text-muted">
          {a.status === "triggered" && a.trigger_price !== null ? (
            <>
              <b className="text-ink">{c.touched(level(a.trigger_price, a.currency).main)}</b>
              {a.triggered_at ? <> · {timeAgo(a.triggered_at, lang)}</> : null}
            </>
          ) : a.kind === "news" && a.news_count ? (
            <>{c.newsSent(a.news_count)} · </>
          ) : null}
          {active ? c.expires(ends) : null}
        </p>

        <div className="flex flex-wrap gap-2 pt-1">
          {a.status === "triggered" || (a.kind === "news" && a.news_count > 0) ? (
            <button
              className="btn btn-primary px-3 py-1.5 text-sm"
              onClick={() => router.push(`/chat/?ask=${encodeURIComponent(askText)}`)}
            >
              <MessageCircle size={15} /> {c.ask}
            </button>
          ) : null}
          {compact ? (
            <Link href={`/ideas/?alert=${a.id}`} className="btn btn-quiet px-3 py-1.5 text-sm">
              {c.title}
            </Link>
          ) : null}
          {active ? (
            <button
              className="btn btn-quiet px-3 py-1.5 text-sm"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                await store.cancel(a.id);
                setBusy(false);
              }}
            >
              <BellOff size={15} /> {c.cancel}
            </button>
          ) : !compact ? (
            <button
              className="btn btn-quiet px-3 py-1.5 text-sm"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                await store.cancel(a.id);
                setBusy(false);
              }}
            >
              <X size={15} /> {c.remove}
            </button>
          ) : null}
        </div>
      </div>
    </article>
  );
}
