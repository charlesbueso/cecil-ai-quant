"use client";

import { ArrowLeft, ChevronDown, Lightbulb } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { useApp } from "@/components/AppProvider";
import { Shell } from "@/components/Shell";
import {
  api,
  type Analytics,
  type AnalyticsConversation,
  type AnalyticsUser,
  type CostParts,
} from "@/lib/api";
import { timeAgo } from "@/lib/i18n";
import { Markdown } from "@/components/chat/Markdown";

export default function AnalyticsPage() {
  return (
    <Shell>
      <AnalyticsView />
    </Shell>
  );
}

// ── Copy (owner-only page, kept local) ───────────────────────────────

const L = {
  en: {
    title: "Analytics",
    sub: "Where every cent goes - by person, conversation, answer and model call.",
    range: (d: number) => `${d} days`,
    spend: "Spend",
    projected: "Projected this month",
    mtd: (v: string) => `${v} so far`,
    answers: "Answers",
    avgAnswer: "Avg cost / answer",
    time: "Time per answer",
    p90: (v: number) => `p90 ${v}s`,
    savings: "Saved by caching",
    insights: "Where to optimize",
    whereMoney: "Where the money goes",
    thinkingNote: (p: string) => `${p} of output is hidden reasoning (thinking).`,
    daily: "Spend per day",
    people: "By person",
    routes: "By route",
    models: "By model",
    purposes: "By purpose",
    tools: "Tools",
    costliest: "Most expensive answers",
    who: "Who",
    cost: "Cost",
    share: "Share",
    avg: "Avg",
    turns: "Turns",
    calls: "Calls",
    secs: "Avg time",
    rounds: "Rounds",
    lastActive: "Last active",
    topRoute: "Top route",
    usedIn: "Turns",
    avgTurn: "Avg turn cost",
    back: "Back",
    conversations: "Conversations",
    openChat: "Open chat",
    question: "Question",
    status: "Status",
    tokens: "Tokens",
    context: (a: number, m: number) => `Avg context ${a.toLocaleString()} tokens · max ${m.toLocaleString()}`,
    callsTable: "Model calls",
    showAnswer: "Show answer",
    hideAnswer: "Hide answer",
    noAnswer: "No answer saved for this turn.",
    parts: { output: "Output", cache_write: "Cache writes", cache_read: "Cache reads", input: "Input", search: "Web search", other: "Voice / other" },
    noData: "No usage in this period yet.",
    ownerOnly: "Only the owner can see analytics.",
    currency: "Currency",
    fxNote: (fx: number) => `Pesos at today's rate: $${fx.toFixed(2)} MXN per dollar`,
  },
  es: {
    title: "Analítica",
    sub: "A dónde se va cada centavo: por persona, conversación, respuesta y llamada al modelo.",
    range: (d: number) => `${d} días`,
    spend: "Gasto",
    projected: "Proyección del mes",
    mtd: (v: string) => `${v} en lo que va`,
    answers: "Respuestas",
    avgAnswer: "Costo prom. / respuesta",
    time: "Tiempo por respuesta",
    p90: (v: number) => `p90 ${v}s`,
    savings: "Ahorro por caché",
    insights: "Dónde optimizar",
    whereMoney: "¿En qué se va el dinero?",
    thinkingNote: (p: string) => `${p} del output es razonamiento interno (thinking).`,
    daily: "Gasto por día",
    people: "Por persona",
    routes: "Por ruta",
    models: "Por modelo",
    purposes: "Por propósito",
    tools: "Herramientas",
    costliest: "Respuestas más caras",
    who: "Quién",
    cost: "Costo",
    share: "Parte",
    avg: "Prom.",
    turns: "Turnos",
    calls: "Llamadas",
    secs: "Tiempo prom.",
    rounds: "Rondas",
    lastActive: "Última vez",
    topRoute: "Ruta principal",
    usedIn: "Turnos",
    avgTurn: "Costo prom. del turno",
    back: "Volver",
    conversations: "Conversaciones",
    openChat: "Abrir chat",
    question: "Pregunta",
    status: "Estado",
    tokens: "Tokens",
    context: (a: number, m: number) => `Contexto prom. ${a.toLocaleString()} tokens · máx ${m.toLocaleString()}`,
    callsTable: "Llamadas al modelo",
    showAnswer: "Ver respuesta",
    hideAnswer: "Ocultar respuesta",
    noAnswer: "No se guardó respuesta en este turno.",
    parts: { output: "Output", cache_write: "Escritura de caché", cache_read: "Lectura de caché", input: "Input", search: "Búsqueda web", other: "Voz / otros" },
    noData: "Todavía no hay uso en este periodo.",
    ownerOnly: "Solo el dueño puede ver la analítica.",
    currency: "Moneda",
    fxNote: (fx: number) => `Pesos al tipo de cambio de hoy: $${fx.toFixed(2)} MXN por dólar`,
  },
};

const PART_KEYS = ["output", "cache_write", "cache_read", "input", "search", "other"] as const;
const VIZ = ["var(--viz-1)", "var(--viz-2)", "var(--viz-3)", "var(--viz-4)", "var(--viz-5)", "var(--viz-6)"];

type Money = (usdValue: number, digits?: number) => string;

/** Amounts are stored in USD; shown in USD or in pesos at today's rate. */
function moneyFormatter(mxn: boolean, fx: number | null): Money {
  const rate = mxn && fx ? fx : 1;
  const prefix = mxn && fx ? "MX$" : "$";
  return (usdValue, digits) => {
    const v = usdValue * rate;
    const d = digits ?? (Math.abs(v) < 0.1 ? 4 : Math.abs(v) < 10 ? 3 : 2);
    return prefix + v.toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
  };
}

const MoneyCtx = createContext<Money>(moneyFormatter(false, null));
const useMoneyFmt = () => useContext(MoneyCtx);
const CCY_KEY = "cecil.analytics.ccy";
const pct = (part: number, total: number) => (total ? `${((part / total) * 100).toFixed(0)}%` : "0%");

// ── Page ─────────────────────────────────────────────────────────────

function AnalyticsView() {
  const { me, lang, handleError } = useApp();
  const c = L[lang];
  const params = useSearchParams();
  const router = useRouter();
  const userId = Number(params.get("u")) || null;
  const convId = Number(params.get("c")) || null;
  const [days, setDays] = useState(30);
  const [data, setData] = useState<Analytics | null>(null);
  const fx = me?.fx_usdmxn ?? null;
  const [ccy, setCcy] = useState<"USD" | "MXN">(() => {
    const saved = typeof window !== "undefined" ? localStorage.getItem(CCY_KEY) : null;
    return saved === "USD" || saved === "MXN" ? saved : me?.currency === "MXN" ? "MXN" : "USD";
  });
  const money = useMemo(() => moneyFormatter(ccy === "MXN", fx), [ccy, fx]);
  const pickCcy = (v: "USD" | "MXN") => {
    setCcy(v);
    localStorage.setItem(CCY_KEY, v);
  };

  useEffect(() => {
    document.title = `${c.title} · Cecil`;
  }, [c.title]);

  useEffect(() => {
    if (me?.role !== "owner") return;
    let alive = true;
    api
      .analytics(days)
      .then((d) => alive && setData(d))
      .catch(handleError);
    return () => {
      alive = false;
    };
  }, [days, me?.role, handleError]);

  if (me?.role !== "owner") return <p className="p-10 text-center text-muted">{c.ownerOnly}</p>;

  const go = (q: string) => router.push(`/analytics/${q ? `?${q}` : ""}`);

  return (
    <MoneyCtx.Provider value={money}>
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto w-full max-w-7xl space-y-7 px-4 py-8 sm:px-6 sm:py-10 min-[1900px]:max-w-[1760px]">
        <header className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="font-display text-4xl font-black tracking-tight">{c.title}</h1>
            <p className="mt-1 text-muted">{c.sub}</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
          <div
            role="radiogroup"
            aria-label={c.currency}
            title={fx ? c.fxNote(fx) : undefined}
            className="inline-flex rounded-xl border-2 border-line bg-surface p-0.5 text-sm shadow-[2px_2px_0_var(--line)]"
          >
            {(["USD", "MXN"] as const).map((v) => (
              <button
                key={v}
                role="radio"
                aria-checked={ccy === v}
                disabled={v === "MXN" && !fx}
                onClick={() => pickCcy(v)}
                className={`touch-target rounded-lg px-3 py-1 font-bold ${
                  ccy === v ? "bg-accent text-accent-ink" : "text-muted hover:text-ink"
                }`}
              >
                {v}
              </button>
            ))}
          </div>
          <div className="inline-flex rounded-xl border-2 border-line bg-surface p-0.5 text-sm shadow-[2px_2px_0_var(--line)]">
            {[7, 30, 90].map((d) => (
              <button
                key={d}
                onClick={() => setDays(d)}
                className={`touch-target rounded-lg px-3 py-1 font-bold ${
                  days === d ? "bg-accent text-accent-ink" : "text-muted hover:text-ink"
                }`}
              >
                {c.range(d)}
              </button>
            ))}
          </div>
          </div>
        </header>

        {convId ? (
          <ConversationDrill id={convId} onBack={() => go(userId ? `u=${userId}` : "")} />
        ) : userId ? (
          <UserDrill id={userId} days={days} onBack={() => go("")} onOpen={(cid) => go(`u=${userId}&c=${cid}`)} />
        ) : !data ? (
          <div className="h-40 animate-pulse rounded-2xl bg-surface-2" />
        ) : data.totals.calls === 0 ? (
          <p className="card p-10 text-center text-muted">{c.noData}</p>
        ) : (
          <Dashboard d={data} onUser={(id) => go(`u=${id}`)} onConv={(id) => go(`c=${id}`)} />
        )}
      </div>
    </div>
    </MoneyCtx.Provider>
  );
}

// ── Dashboard ────────────────────────────────────────────────────────

function Dashboard({ d, onUser, onConv }: { d: Analytics; onUser: (id: number) => void; onConv: (id: number) => void }) {
  const usd = useMoneyFmt();
  const { lang } = useApp();
  const c = L[lang];
  const t = d.totals;
  // color follows the person (stable by id), never their spend rank
  const userColor = useMemo(() => {
    const ids = [...d.by_user].map((u) => u.who).sort();
    return (who: string) => VIZ[ids.indexOf(who) % VIZ.length];
  }, [d.by_user]);

  return (
    <>
      <section className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <Kpi label={c.spend} value={usd(t.cost_usd, 2)} sub={`${t.calls} ${c.calls.toLowerCase()}`} />
        <Kpi label={c.projected} value={usd(t.projected_month_usd, 2)} sub={c.mtd(usd(t.month_to_date_usd, 2))} />
        <Kpi label={c.answers} value={String(t.answers)} sub={`${t.turns} ${c.turns.toLowerCase()}`} />
        <Kpi label={c.avgAnswer} value={usd(t.avg_cost_per_answer_usd, 3)} />
        <Kpi
          label={c.time}
          value={t.median_seconds !== null ? `${t.median_seconds}s` : "-"}
          sub={t.p90_seconds !== null ? c.p90(t.p90_seconds) : undefined}
        />
        <Kpi label={c.savings} value={usd(t.cache_savings_usd, 2)} tone="good" />
      </section>

      {d.insights.length ? (
        <section className="card border-l-[6px] p-5">
          <h2 className="mb-3 flex items-center gap-2 font-display text-xl font-black">
            <Lightbulb size={20} className="text-orange" /> {c.insights}
          </h2>
          <ul className="space-y-2">
            {d.insights.map((s) => (
              <li key={s} className="flex gap-2">
                <span className="mt-2 h-2 w-2 shrink-0 rounded-full bg-orange" />
                <span>{s}</span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <div className="grid gap-7 xl:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <CostPartsCard parts={d.cost_parts} total={t.cost_usd} context={c.context(t.avg_context_tokens, t.max_context_tokens)} />
        <DailyChart d={d} color={userColor} />
      </div>

      <Card title={c.people}>
        <Table
          head={[c.who, c.answers, c.cost, c.avg, c.share, c.topRoute, c.lastActive]}
          rows={d.by_user.map((u) => ({
            key: String(u.user_id),
            onClick: u.user_id ? () => onUser(u.user_id!) : undefined,
            cells: [
              <span key="w" className="flex items-center gap-2 font-bold">
                <span className="h-3 w-3 shrink-0 rounded-sm border-2 border-line" style={{ background: userColor(u.who) }} />
                {u.who}
                {u.role === "owner" ? <span className="chip py-0 text-[0.65rem]">owner</span> : null}
              </span>,
              u.answers,
              usd(u.cost_usd),
              usd(u.avg_cost_usd),
              <ShareBar key="s" pct={u.share_pct} />,
              u.top_route ?? "-",
              u.last_active ? timeAgo(u.last_active, lang) : "-",
            ],
          }))}
        />
      </Card>

      <div className="grid gap-7 lg:grid-cols-2">
        <Card title={c.routes}>
          <Table
            head={["Route", c.turns, c.cost, c.avg, c.secs, c.rounds]}
            rows={d.by_route.map((r) => ({
              key: r.route,
              cells: [<b key="r">{r.route}</b>, r.turns, usd(r.cost_usd), usd(r.avg_cost_usd), `${r.avg_seconds}s`, r.avg_rounds],
            }))}
          />
        </Card>
        <Card title={c.models}>
          <Table
            head={["Model", c.calls, c.cost, "Output tok."]}
            rows={d.by_model.map((m) => ({
              key: m.model,
              cells: [<b key="m">{m.model}</b>, m.calls, usd(m.cost_usd), m.output_tokens.toLocaleString()],
            }))}
          />
        </Card>
        <Card title={c.purposes}>
          <Table
            head={["Purpose", c.calls, c.cost, c.share]}
            rows={d.by_purpose.map((p) => ({
              key: p.purpose,
              cells: [<b key="p">{p.purpose}</b>, p.calls, usd(p.cost_usd), pct(p.cost_usd, t.cost_usd)],
            }))}
          />
        </Card>
        <Card title={c.tools}>
          <Table
            head={["Tool", c.calls, c.usedIn, c.avgTurn]}
            rows={d.tools.map((x) => ({
              key: x.tool,
              cells: [<code key="t">{x.tool}</code>, x.calls, x.turns, usd(x.avg_turn_cost_usd)],
            }))}
          />
        </Card>
      </div>

      <Card title={c.costliest}>
        <Table
          head={[c.who, "Route", c.status, c.rounds, c.secs, c.cost, ""]}
          rows={d.costliest.map((x) => ({
            key: String(x.id),
            onClick: x.conversation_id ? () => onConv(x.conversation_id!) : undefined,
            cells: [
              <b key="w">{x.who}</b>,
              x.route ?? "-",
              <Status key="s" s={x.status} />,
              x.rounds,
              x.ms ? `${(x.ms / 1000).toFixed(1)}s` : "-",
              <b key="c">{usd(x.cost_usd)}</b>,
              <span key="a" className="text-xs text-muted">{timeAgo(x.started_at, lang)}</span>,
            ],
          }))}
        />
      </Card>
    </>
  );
}

// ── Building blocks ──────────────────────────────────────────────────

function Kpi({ label, value, sub, tone }: { label: string; value: string; sub?: string; tone?: "good" }) {
  return (
    <div className="card @container min-w-0 p-4">
      <p className="text-xs font-bold tracking-wide text-muted uppercase">{label}</p>
      {/* Scales with the card so long peso amounts (MX$1,234.56) never spill out */}
      <p
        className={`mt-1 font-display text-[clamp(1.2rem,16cqi,1.875rem)] leading-none font-black tabular-nums [overflow-wrap:anywhere] ${
          tone === "good" ? "text-good" : ""
        }`}
      >
        {value}
      </p>
      {sub ? <p className="mt-1.5 text-xs text-muted">{sub}</p> : null}
    </div>
  );
}

function Card({ title, children, action }: { title: string; children: React.ReactNode; action?: React.ReactNode }) {
  return (
    <section className="card min-w-0 p-5">
      <div className="mb-3 flex items-center justify-between gap-3">
        <h2 className="font-display text-xl font-black">{title}</h2>
        {action}
      </div>
      {children}
    </section>
  );
}

function Table({
  head,
  rows,
}: {
  head: string[];
  rows: { key: string; cells: React.ReactNode[]; onClick?: () => void }[];
}) {
  return (
    <div className="-mx-5 overflow-x-auto px-5">
      <table className="w-full text-sm tabular-nums">
        <thead>
          <tr className="border-b-2 border-line text-left text-xs tracking-wide text-muted uppercase">
            {head.map((h, i) => (
              <th key={i} className="py-2 pr-4 font-bold whitespace-nowrap">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr
              key={r.key}
              onClick={r.onClick}
              className={`border-b border-line-soft last:border-0 ${r.onClick ? "cursor-pointer hover:bg-surface-2" : ""}`}
            >
              {r.cells.map((cell, i) => (
                <td key={i} className="py-2 pr-4 whitespace-nowrap">
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ShareBar({ pct: p }: { pct: number }) {
  return (
    <span className="flex items-center gap-2">
      <span className="h-2.5 w-20 overflow-hidden rounded-full border border-line bg-surface-2">
        <span className="block h-full bg-accent" style={{ width: `${Math.min(100, p)}%` }} />
      </span>
      <span className="text-xs">{p.toFixed(0)}%</span>
    </span>
  );
}

function Status({ s }: { s: string }) {
  const bg = s === "ok" ? "bg-[#9fd9b0]" : s === "error" || s === "refusal" ? "bg-[#f7c6b8]" : "bg-[#fbe7a6]";
  return <span className={`rounded-md border-2 border-line px-1.5 text-xs font-bold text-[#1b1714] ${bg}`}>{s}</span>;
}

/** 100% stacked bar of cost components, with a labeled legend (values always visible). */
function CostPartsCard({ parts, total, context }: { parts: CostParts; total: number; context: string }) {
  const usd = useMoneyFmt();
  const { lang } = useApp();
  const c = L[lang];
  const items = PART_KEYS.map((k, i) => ({ k, v: parts[k] || 0, color: VIZ[i] })).filter((x) => x.v > 0);
  return (
    <Card title={c.whereMoney}>
      <div className="flex h-8 w-full overflow-hidden rounded-lg border-2 border-line" role="img" aria-label={c.whereMoney}>
        {items.map((x) => (
          <span
            key={x.k}
            title={`${c.parts[x.k]}: ${usd(x.v)} (${pct(x.v, total)})`}
            className="h-full border-r-2 border-surface last:border-r-0"
            style={{ width: `${(x.v / total) * 100}%`, background: x.color }}
          />
        ))}
      </div>
      <ul className="mt-4 space-y-2 text-sm">
        {items.map((x) => (
          <li key={x.k} className="flex items-center justify-between gap-3">
            <span className="flex items-center gap-2">
              <span className="h-3 w-3 rounded-sm border-2 border-line" style={{ background: x.color }} />
              {c.parts[x.k]}
            </span>
            <span className="tabular-nums">
              <b>{usd(x.v)}</b> <span className="text-muted">· {pct(x.v, total)}</span>
            </span>
          </li>
        ))}
      </ul>
      <p className="mt-4 text-xs text-muted">
        {parts.thinking > 0 ? `${c.thinkingNote(pct(parts.thinking, parts.output))} ` : ""}
        {context}
      </p>
    </Card>
  );
}

/** Daily spend, stacked by person, with a hover tooltip. */
function DailyChart({ d, color }: { d: Analytics; color: (who: string) => string }) {
  const usd = useMoneyFmt();
  const { lang } = useApp();
  const c = L[lang];
  const [hover, setHover] = useState<number | null>(null);
  const max = Math.max(...d.daily.map((x) => x.cost_usd), 0.0001);
  const people = d.by_user.map((u) => u.who);
  const W = 100 / d.daily.length;
  const h = hover !== null ? d.daily[hover] : null;
  return (
    <Card
      title={c.daily}
      action={
        <span className="flex flex-wrap justify-end gap-3 text-xs">
          {people.map((p) => (
            <span key={p} className="flex items-center gap-1.5">
              <span className="h-3 w-3 rounded-sm border-2 border-line" style={{ background: color(p) }} />
              {p}
            </span>
          ))}
        </span>
      }
    >
      <div className="relative">
        <svg viewBox="0 0 100 50" preserveAspectRatio="none" className="h-56 w-full" onMouseLeave={() => setHover(null)}>
          {[0.25, 0.5, 0.75].map((g) => (
            <line key={g} x1="0" x2="100" y1={50 - g * 48} y2={50 - g * 48} stroke="var(--chart-grid)" strokeWidth="0.3" vectorEffect="non-scaling-stroke" />
          ))}
          {d.daily.map((day, i) => {
            let y = 50;
            return (
              <g key={day.date} onMouseEnter={() => setHover(i)}>
                <rect x={i * W} y="0" width={W} height="50" fill="transparent" />
                {people.map((p) => {
                  const v = day.by_user[p] || 0;
                  if (!v) return null;
                  const hh = (v / max) * 48;
                  y -= hh;
                  return (
                    <rect
                      key={p}
                      x={i * W + W * 0.15}
                      y={y}
                      width={W * 0.7}
                      height={Math.max(hh - 0.4, 0.3)}
                      fill={color(p)}
                      opacity={hover === null || hover === i ? 1 : 0.45}
                    />
                  );
                })}
              </g>
            );
          })}
        </svg>
        {h ? (
          <div
            className="pointer-events-none absolute top-1 z-10 min-w-40 rounded-xl border-2 border-line bg-surface p-2.5 text-xs shadow-[3px_3px_0_var(--line)]"
            style={{ left: `clamp(0px, calc(${(hover! + 0.5) * W}% - 5rem), calc(100% - 10rem))` }}
          >
            <p className="font-bold">{h.date}</p>
            {people
              .filter((p) => h.by_user[p])
              .map((p) => (
                <p key={p} className="flex justify-between gap-3 tabular-nums">
                  <span>{p}</span>
                  <b>{usd(h.by_user[p])}</b>
                </p>
              ))}
            <p className="mt-1 flex justify-between gap-3 border-t border-line-soft pt-1 tabular-nums">
              <span>{c.answers}</span>
              <b>{h.answers}</b>
            </p>
          </div>
        ) : null}
        <div className="mt-1 flex justify-between text-[0.7rem] text-muted tabular-nums">
          <span>{d.daily[0]?.date.slice(5)}</span>
          <span>max {usd(max)}/día</span>
          <span>{d.daily[d.daily.length - 1]?.date.slice(5)}</span>
        </div>
      </div>
    </Card>
  );
}

// ── Drill-downs ──────────────────────────────────────────────────────

function UserDrill({ id, days, onBack, onOpen }: { id: number; days: number; onBack: () => void; onOpen: (cid: number) => void }) {
  const usd = useMoneyFmt();
  const { lang, handleError } = useApp();
  const c = L[lang];
  const [u, setU] = useState<AnalyticsUser | null>(null);
  useEffect(() => {
    let alive = true;
    api
      .analyticsUser(id, days)
      .then((d) => alive && setU(d))
      .catch(handleError);
    return () => {
      alive = false;
    };
  }, [id, days, handleError]);
  if (!u) return <div className="h-40 animate-pulse rounded-2xl bg-surface-2" />;
  return (
    <>
      <button className="btn btn-quiet text-sm" onClick={onBack}>
        <ArrowLeft size={16} /> {c.back}
      </button>
      <div className="grid gap-7 xl:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <div className="space-y-4">
          <div className="card p-5">
            <p className="text-xs font-bold tracking-wide text-muted uppercase">{u.user?.role}</p>
            <h2 className="font-display text-3xl font-black">{u.user?.display_name}</h2>
            <p className="text-sm text-muted">{u.user?.email}</p>
            <p className="mt-3 font-display text-4xl font-black tabular-nums">{usd(u.cost_usd, 2)}</p>
          </div>
          <CostPartsCard parts={u.cost_parts} total={u.cost_usd || 1e-9} context="" />
        </div>
        <Card title={c.conversations}>
          <Table
            head={["", c.turns, c.answers, c.cost, c.secs]}
            rows={u.conversations.map((v) => ({
              key: String(v.id),
              onClick: () => onOpen(v.id),
              cells: [
                <span key="t" className="block max-w-[22rem] truncate font-semibold">{v.title || "…"}</span>,
                v.turns,
                v.answers,
                <b key="c">{usd(v.cost_usd)}</b>,
                `${(v.avg_ms / 1000).toFixed(1)}s`,
              ],
            }))}
          />
        </Card>
      </div>
    </>
  );
}

function ConversationDrill({ id, onBack }: { id: number; onBack: () => void }) {
  const usd = useMoneyFmt();
  const { lang, handleError } = useApp();
  const c = L[lang];
  const [d, setD] = useState<AnalyticsConversation | null>(null);
  const [open, setOpen] = useState<number | null>(null);
  const [shown, setShown] = useState<Set<number>>(() => new Set());
  useEffect(() => {
    let alive = true;
    api
      .analyticsConversation(id)
      .then((x) => alive && setD(x))
      .catch(handleError);
    return () => {
      alive = false;
    };
  }, [id, handleError]);
  if (!d) return <div className="h-40 animate-pulse rounded-2xl bg-surface-2" />;
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button className="btn btn-quiet text-sm" onClick={onBack}>
          <ArrowLeft size={16} /> {c.back}
        </button>
        <Link href={`/chat/?c=${id}`} className="btn btn-primary text-sm">
          {c.openChat}
        </Link>
      </div>
      <div className="card p-5">
        <p className="text-sm text-muted">{d.conversation?.who}</p>
        <h2 className="font-display text-2xl font-black">{d.conversation?.title}</h2>
        <p className="mt-2 font-display text-3xl font-black tabular-nums">{usd(d.cost_usd)}</p>
      </div>
      <div className="space-y-4">
        {d.turns.map((t, i) => {
          const total = t.cost_usd || 1e-9;
          const items = PART_KEYS.map((k, j) => ({ k, v: t.cost_parts[k] || 0, color: VIZ[j] })).filter((x) => x.v > 0);
          return (
            <article key={t.id} className="card p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0 flex-1">
                  <p className="text-xs text-muted">
                    #{i + 1} · {timeAgo(t.started_at, lang)} · {t.route ?? "-"} · {t.model ?? "-"}
                  </p>
                  <p className="mt-1 whitespace-pre-line font-semibold">{t.question || "…"}</p>
                </div>
                <div className="text-right">
                  <p className="font-display text-2xl font-black tabular-nums">{usd(t.cost_usd)}</p>
                  <p className="text-xs text-muted tabular-nums">
                    {t.ms ? `${(t.ms / 1000).toFixed(1)}s` : "-"} · {t.rounds} {c.rounds.toLowerCase()} · <Status s={t.status} />
                  </p>
                </div>
              </div>
              <div className="mt-3 flex h-4 w-full overflow-hidden rounded-md border-2 border-line">
                {items.map((x) => (
                  <span
                    key={x.k}
                    title={`${c.parts[x.k]}: ${usd(x.v)} (${pct(x.v, total)})`}
                    className="h-full border-r-2 border-surface last:border-r-0"
                    style={{ width: `${(x.v / total) * 100}%`, background: x.color }}
                  />
                ))}
              </div>
              <p className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
                {items.map((x) => (
                  <span key={x.k} className="flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-sm" style={{ background: x.color }} />
                    {c.parts[x.k]} {usd(x.v)} ({pct(x.v, total)})
                  </span>
                ))}
              </p>
              {t.tools.length ? (
                <p className="mt-3 flex flex-wrap gap-1.5">
                  {t.tools.map((tool, j) => (
                    <code key={j} className="chip py-0 text-[0.7rem]">
                      {tool}
                    </code>
                  ))}
                </p>
              ) : null}
              <button
                className="touch-target mt-3 flex items-center gap-1 text-xs font-bold text-muted hover:text-ink"
                aria-expanded={shown.has(t.id)}
                onClick={() =>
                  setShown((s) => {
                    const n = new Set(s);
                    if (n.has(t.id)) n.delete(t.id);
                    else n.add(t.id);
                    return n;
                  })
                }
              >
                <ChevronDown size={14} className={shown.has(t.id) ? "rotate-180" : ""} />
                {shown.has(t.id) ? c.hideAnswer : c.showAnswer}
                {t.plans.length ? ` · ${t.plans.map((p) => p.ticker).join(", ")}` : ""}
              </button>
              {shown.has(t.id) ? (
                <div className="mt-2 space-y-3 rounded-xl border-2 border-line bg-surface-2 p-3 sm:p-4">
                  {t.plans.length ? (
                    <ul className="flex flex-wrap gap-2">
                      {t.plans.map((p, j) => (
                        <li key={j} className="chip gap-2 py-1 text-xs tabular-nums">
                          <span className="font-black">{p.ticker}</span>
                          <span>
                            {p.entry} → {p.target} · stop {p.stop}
                          </span>
                          {p.win_pct != null ? <span className="text-muted">{Math.round(p.win_pct)}%</span> : null}
                        </li>
                      ))}
                    </ul>
                  ) : null}
                  {t.answer ? (
                    <div className="text-sm sm:max-h-[32rem] sm:overflow-y-auto">
                      <Markdown text={t.answer} />
                    </div>
                  ) : (
                    <p className="text-sm text-muted">{c.noAnswer}</p>
                  )}
                </div>
              ) : null}
              <button
                className="touch-target mt-3 flex items-center gap-1 text-xs font-bold text-muted hover:text-ink"
                onClick={() => setOpen(open === t.id ? null : t.id)}
              >
                <ChevronDown size={14} className={open === t.id ? "rotate-180" : ""} />
                {c.callsTable} ({t.calls.length})
              </button>
              {open === t.id ? (
                <div className="mt-2">
                  <Table
                    head={["Purpose", "Model", "In", "Out", "Cache W", "Cache R", "Think/Text", "ms", c.cost]}
                    rows={t.calls.map((k, j) => ({
                      key: String(j),
                      cells: [
                        k.purpose,
                        k.model,
                        k.input_tokens.toLocaleString(),
                        k.output_tokens.toLocaleString(),
                        k.cache_write_tokens.toLocaleString(),
                        k.cache_read_tokens.toLocaleString(),
                        k.thinking_chars !== null || k.text_chars !== null
                          ? `${(k.thinking_chars ?? 0).toLocaleString()} / ${(k.text_chars ?? 0).toLocaleString()}`
                          : "-",
                        k.ms ?? "-",
                        <b key="c">{usd(k.cost_usd)}</b>,
                      ],
                    }))}
                  />
                </div>
              ) : null}
            </article>
          );
        })}
      </div>
    </>
  );
}
