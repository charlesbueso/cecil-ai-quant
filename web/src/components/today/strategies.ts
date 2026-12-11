import type { Setup, StrategyId, TodaySetups } from "@/lib/api";

/** Copy for Today's rotating strategies (rules and numbers live in backend/cecil/strategies.py). */
type Copy = {
  name: string;
  short: string;
  why: string;
  signal: (s: Setup) => string;
};

const pct = (v: number | undefined, sign = true) =>
  v === undefined ? "" : `${sign && v > 0 ? "+" : ""}${v.toFixed(Math.abs(v) >= 10 ? 0 : 1)}%`;

const ES: Record<StrategyId, Copy> = {
  momentum: {
    name: "Momentum de 12 meses",
    short: "Momentum",
    why: "Las que más subieron en el último año (sin contar el último mes) y siguen arriba de su promedio de 200 días. Stop a 3× su rango diario promedio, objetivo al doble del stop.",
    signal: (s) => `${pct(s.signal.mom_12_1_pct)} en 12 meses`,
  },
  streak: {
    name: "Racha",
    short: "Racha",
    why: "Las que en su historia más seguido llegaron a +10% antes de caer 5% en 10 días hábiles.",
    signal: (s) => `${Math.round(s.win_pct)}% prob. estimada`,
  },
  highs: {
    name: "Máximos de 52 semanas",
    short: "Máximos",
    why: "A menos de 2% de su máximo del año, en tendencia alcista; primero las que más subieron en 6 meses.",
    signal: (s) =>
      (s.signal.from_high_pct ?? 0) >= -0.05 ? "en su máximo del año" : `a ${pct(s.signal.from_high_pct, false).replace("-", "")} de su máximo`,
  },
  rebound: {
    name: "Rebote de la semana",
    short: "Rebote",
    why: "Las que más cayeron en 5 días entre las más operadas, pero siguen arriba de su promedio de 200 días. Apuesta corta a un rebote.",
    signal: (s) => `${pct(s.signal.ret5_pct)} en la semana`,
  },
};

const EN: Record<StrategyId, Copy> = {
  momentum: {
    name: "12-month momentum",
    short: "Momentum",
    why: "The biggest gainers of the past year (skipping the last month) still above their 200-day average. Stop at 3× their average daily range, target twice the stop.",
    signal: (s) => `${pct(s.signal.mom_12_1_pct)} in 12 months`,
  },
  streak: {
    name: "Hot streak",
    short: "Streak",
    why: "Stocks whose history most often reached +10% before falling 5% within 10 trading days.",
    signal: (s) => `${Math.round(s.win_pct)}% est. chance`,
  },
  highs: {
    name: "52-week highs",
    short: "Highs",
    why: "Within 2% of their yearly high in an uptrend; strongest 6-month gainers first.",
    signal: (s) =>
      (s.signal.from_high_pct ?? 0) >= -0.05 ? "at its yearly high" : `${pct(s.signal.from_high_pct, false).replace("-", "")} below its high`,
  },
  rebound: {
    name: "Weekly rebound",
    short: "Rebound",
    why: "The biggest 5-day losers among the most-traded stocks, still above their 200-day average. A short bounce bet.",
    signal: (s) => `${pct(s.signal.ret5_pct)} this week`,
  },
};

export function strategyCopy(lang: string): Record<StrategyId, Copy> {
  return lang === "es" ? ES : EN;
}

/** The followed idea's strategy name, from its source ("today:momentum"), if any. */
export function sourceName(source: string | null | undefined, lang: string): string | null {
  const sid = source?.startsWith("today:") ? (source.slice(6) as StrategyId) : null;
  return sid && sid in ES ? strategyCopy(lang)[sid].name : null;
}

export function backtestLine(st: TodaySetups, lang: string): string {
  const b = st.backtest;
  const per = b.period.replace("-", "–");
  return lang === "es"
    ? `En pruebas ${per}: ${pct(b.avg_pct)} promedio por operación vs ${pct(b.any_pct)} de cualquier acción con el mismo plan. Sin garantía: no es estadísticamente comprobado.`
    : `Tested ${per}: ${pct(b.avg_pct)} average per trade vs ${pct(b.any_pct)} for any stock with the same plan. No guarantee: not statistically proven.`;
}
