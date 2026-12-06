"use client";

import { AlertCircle, Check, ChevronDown, Info, LoaderCircle, X } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import type { Alert, ChartSpec, Clarify, Idea, Lang, Message, Step } from "@/lib/api";
import { AlertCard } from "../alerts/AlertCard";
import { PlanCard } from "../ideas/PlanCard";
import { useApp } from "../AppProvider";
import { Logo } from "../Logo";
import { AuthImage } from "./AuthImage";
import { ChartView } from "./ChartView";
import { Markdown } from "./Markdown";

export interface LiveTurn {
  startedAt: number;
  steps: Step[];
  route: { route: string; label: string; eta_s: number; model: string | null } | null;
  thinking: string;
  text: string;
  charts: ChartSpec[];
  plans: Idea[];
  alerts: Alert[];
  clarify: Clarify | null;
  notices: string[];
  error: string | null;
}

export function newLiveTurn(): LiveTurn {
  return {
    startedAt: Date.now(),
    steps: [],
    route: null,
    thinking: "",
    text: "",
    charts: [],
    plans: [],
    alerts: [],
    clarify: null,
    notices: [],
    error: null,
  };
}

const ROUTE_LABEL: Record<Lang, Record<string, string>> = {
  en: {
    instant: "Quick answer",
    quick: "Quick take",
    analysis: "Careful analysis",
    deep_dive: "Deep dive",
    clarify: "One question first",
  },
  es: {
    instant: "Respuesta rápida",
    quick: "Opinión rápida",
    analysis: "Análisis cuidadoso",
    deep_dive: "Análisis a fondo",
    clarify: "Una pregunta antes",
  },
};

// ── User ─────────────────────────────────────────────────────────────

export function UserMessage({ msg }: { msg: Message }) {
  return (
    <div className="flex animate-rise justify-end">
      <div className="max-w-[88%] min-w-0 space-y-2 sm:max-w-[80%]">
        {msg.attachments?.length ? (
          <div className="flex flex-wrap justify-end gap-2">
            {msg.attachments.map((id) => (
              <AuthImage key={id} id={id} className="h-28 w-28 rounded-xl border-2 border-line shadow-[3px_3px_0_var(--line)]" />
            ))}
          </div>
        ) : null}
        {msg.text ? (
          <div className="rounded-2xl rounded-br-sm border-2 border-line bg-pink px-4 py-2.5 font-medium whitespace-pre-wrap text-[#1b1714] shadow-[3px_3px_0_var(--line)]">
            {msg.text}
          </div>
        ) : null}
      </div>
    </div>
  );
}

// ── Assistant (finished or live) ─────────────────────────────────────

export function AssistantMessage({
  msg,
  live,
  canPick,
  onPick,
  convId,
}: {
  msg?: Message;
  live?: LiveTurn;
  canPick: boolean;
  onPick: (option: string) => void;
  convId?: number | null;
}) {
  const { t, lang, me } = useApp();
  const isLive = !!live;
  const text = live ? live.text : (msg?.text ?? "");
  const charts = live ? live.charts : (msg?.charts ?? []);
  const plans = live ? live.plans : (msg?.plans ?? []);
  const alerts = live ? live.alerts : (msg?.alerts ?? []);
  const steps = live ? live.steps : (msg?.steps ?? []);
  const clarify = live ? live.clarify : (msg?.clarify ?? null);
  const routeKey = live ? live.route?.route : msg?.route;
  const routeLabel = live?.route?.label ?? (routeKey ? ROUTE_LABEL[lang][routeKey] : undefined);
  const owner = me?.role === "owner";

  return (
    <div className="flex animate-rise gap-2 sm:gap-3">
      <div className="pt-0.5">
        <Logo size={40} className="h-8 w-8 sm:h-10 sm:w-10" />
      </div>
      <div className="min-w-0 flex-1 space-y-3">
        {isLive ? <LiveProgress live={live} /> : null}

        {charts.map((c, i) => (
          <ChartView key={i} spec={c} />
        ))}

        {plans.length ? (
          <div className={`grid gap-3 ${plans.length > 1 ? "xl:grid-cols-2" : ""}`}>
            {plans.map((p) => (
              <PlanCard key={p.id} plan={p} />
            ))}
          </div>
        ) : null}

        {alerts.length ? (
          <div className={`grid gap-3 ${alerts.length > 1 ? "xl:grid-cols-2" : ""}`}>
            {alerts.map((a) => (
              <AlertCard key={a.id} alert={a} compact />
            ))}
          </div>
        ) : null}

        {clarify ? (
          <div className="space-y-3">
            <p className="font-display text-xl font-bold">{clarify.question}</p>
            {clarify.options.length ? (
              <>
                <div className="flex flex-wrap gap-2">
                  {clarify.options.map((o) => (
                    <button
                      key={o}
                      disabled={!canPick}
                      onClick={() => onPick(o)}
                      className="btn btn-yellow rounded-full px-4 py-1.5 text-sm"
                    >
                      {o}
                    </button>
                  ))}
                </div>
                {canPick ? <p className="text-sm text-muted">{t.pickOne}</p> : null}
              </>
            ) : null}
          </div>
        ) : text ? (
          <Markdown text={text} streaming={isLive && !live?.error} />
        ) : null}

        {(live ? live.notices : (msg?.notices ?? [])).map((n, i) => (
          <Callout key={i} tone="info">
            {n}
          </Callout>
        ))}
        {(live ? live.error : msg?.error) ? (
          <Callout tone="bad">{live ? live.error : msg?.error}</Callout>
        ) : null}

        {!isLive && (steps.length > 0 || routeLabel) ? (
          <WorkLog
            steps={steps}
            routeLabel={routeLabel}
            model={owner ? msg?.model : null}
            cost={owner ? msg?.cost_usd : undefined}
            analyticsHref={owner && convId ? `/analytics/?c=${convId}` : undefined}
          />
        ) : null}
      </div>
    </div>
  );
}

function Callout({ tone, children }: { tone: "info" | "bad"; children: React.ReactNode }) {
  return (
    <div
      className={`flex items-start gap-2.5 rounded-xl border-2 border-line px-3.5 py-2.5 text-sm font-medium text-[#1b1714] ${
        tone === "bad" ? "bg-[#f7c6b8]" : "bg-[#fbe7a6]"
      }`}
    >
      {tone === "bad" ? (
        <AlertCircle size={16} className="mt-0.5 shrink-0" />
      ) : (
        <Info size={16} className="mt-0.5 shrink-0" />
      )}
      <span>{children}</span>
    </div>
  );
}

// ── Live progress: route, timer, steps, reasoning ────────────────────

function useElapsed(startedAt: number) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);
  return Math.max(0, Math.floor((now - startedAt) / 1000));
}

function LiveProgress({ live }: { live: LiveTurn }) {
  const { t } = useApp();
  const elapsed = useElapsed(live.startedAt);
  const [showThinking, setShowThinking] = useState(false);
  const writing = live.text.length > 0;
  const done = !!live.clarify || !!live.error;
  if (done && !live.steps.length) return null;

  const eta = live.route?.eta_s ?? 0;
  const progress = eta ? Math.min(0.95, elapsed / eta) : 0;
  const thinkingTail = live.thinking.slice(-320);

  return (
    <div className="card overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b-2 border-line bg-yellow px-4 py-2 text-sm text-[#1b1714]">
        <span className="flex items-center gap-2 font-bold">
          {!writing && !done ? <LoaderCircle size={15} className="animate-spin" /> : null}
          {live.route?.label ?? t.thinking}
          {eta ? <span className="font-medium opacity-70">· {t.usually(eta)}</span> : null}
        </span>
        <span className="rounded-md border-2 border-[#1b1714] bg-[#fbf6e8] px-1.5 text-xs font-bold tabular-nums">
          {t.elapsed(elapsed)}
        </span>
      </div>
      <div className="space-y-3 px-4 py-3.5">

      {eta && !writing && !done ? (
        <div className="h-3 overflow-hidden rounded-full border-2 border-line bg-surface-2">
          <div
            className="h-full rounded-full bg-[repeating-linear-gradient(-45deg,var(--orange)_0_6px,var(--yellow)_6px_12px)] transition-[width] duration-1000 ease-linear"
            style={{ width: `${progress * 100}%` }}
          />
        </div>
      ) : null}

      {live.steps.length ? <StepList steps={live.steps} /> : null}

      {live.thinking && !writing ? (
        <div>
          <button
            className="flex items-center gap-1 text-xs font-medium text-muted hover:text-ink"
            onClick={() => setShowThinking((s) => !s)}
          >
            <ChevronDown
              size={14}
              className={`transition-transform ${showThinking ? "rotate-180" : ""}`}
            />
            {showThinking ? t.hideReasoning : t.showReasoning}
          </button>
          <p
            className={`mt-1.5 text-sm whitespace-pre-wrap text-muted italic ${
              showThinking ? "max-h-64 overflow-y-auto" : "line-clamp-2"
            }`}
          >
            {showThinking ? live.thinking : thinkingTail}
          </p>
        </div>
      ) : null}

      {elapsed > 25 && !writing && !done ? (
        <p className="text-xs text-muted">{t.answerLater}</p>
      ) : null}
      </div>
    </div>
  );
}

function StepList({ steps }: { steps: Step[] }) {
  return (
    <ul className="space-y-1.5 text-sm">
      {steps.map((s) => (
        <li key={s.id} className="flex items-center gap-2.5">
          {s.status === "running" ? (
            <span className="grid h-5 w-5 shrink-0 place-items-center rounded-full border-2 border-line bg-yellow text-[#1b1714]">
              <LoaderCircle size={11} className="animate-spin" strokeWidth={3} />
            </span>
          ) : s.status === "done" ? (
            <span className="grid h-5 w-5 shrink-0 place-items-center rounded-full border-2 border-line bg-grass text-white">
              <Check size={11} strokeWidth={3.5} />
            </span>
          ) : (
            <span className="grid h-5 w-5 shrink-0 place-items-center rounded-full border-2 border-line bg-red text-white">
              <X size={11} strokeWidth={3.5} />
            </span>
          )}
          <span className={s.status === "running" ? "font-semibold" : "text-muted"}>{s.label}</span>
          {s.ms !== undefined && s.status !== "running" ? (
            <span className="text-xs text-muted/70 tabular-nums">
              {s.ms < 1000 ? `${s.ms}ms` : `${(s.ms / 1000).toFixed(1)}s`}
            </span>
          ) : null}
        </li>
      ))}
    </ul>
  );
}

function WorkLog({
  steps,
  routeLabel,
  model,
  cost,
  analyticsHref,
}: {
  steps: Step[];
  routeLabel?: string;
  model?: string | null;
  cost?: number;
  analyticsHref?: string;
}) {
  const { t } = useApp();
  const meta = [routeLabel, model, cost ? t.cost(cost) : null].filter(Boolean).join(" · ");
  const link = analyticsHref ? (
    <Link href={analyticsHref} className="hit-area text-xs font-bold text-accent hover:underline">
      {t.analytics} →
    </Link>
  ) : null;
  if (!steps.length) {
    return meta || link ? (
      <p className="flex flex-wrap items-center gap-3 text-xs text-muted">
        {meta}
        {link}
      </p>
    ) : null;
  }
  return (
    <div className="flex flex-wrap items-start gap-x-3">
    {link ? <div className="order-2 pt-0.5">{link}</div> : null}
    <details className="group text-sm">
      <summary className="touch-target flex cursor-pointer list-none items-center gap-1.5 text-xs font-semibold text-muted hover:text-ink">
        <ChevronDown size={14} className="transition-transform group-open:rotate-180" />
        {t.howIWorked} ({steps.length}){meta ? ` · ${meta}` : ""}
      </summary>
      <div className="mt-2 pl-5">
        <StepList steps={steps} />
      </div>
    </details>
    </div>
  );
}
