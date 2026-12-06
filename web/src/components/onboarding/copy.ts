import type { Lang } from "@/lib/api";

// Investor profile questions (codes must match backend/cecil/profile.py).
export const PROFILE_QUESTIONS: {
  key: string;
  multi: boolean;
  label: Record<Lang, string>;
  options: { code: string; label: Record<Lang, string> }[];
}[] = [
  {
    key: "experience",
    multi: false,
    label: { es: "¿Cuál es tu nivel como inversionista?", en: "What's your level as an investor?" },
    options: [
      { code: "starting", label: { es: "Empezando", en: "Just starting" } },
      { code: "intermediate", label: { es: "Intermedio", en: "Intermediate" } },
      { code: "advanced", label: { es: "Avanzado", en: "Advanced" } },
      { code: "pro", label: { es: "Trader de tiempo completo", en: "Full-time trader" } },
    ],
  },
  {
    key: "style",
    multi: true,
    label: { es: "¿Cómo inviertes?", en: "How do you invest?" },
    options: [
      { code: "buy_hold", label: { es: "Largo plazo (buy & hold)", en: "Long term (buy & hold)" } },
      { code: "swing", label: { es: "Swing trading", en: "Swing trading" } },
      { code: "day", label: { es: "Day trading", en: "Day trading" } },
      { code: "dividends", label: { es: "Dividendos", en: "Dividends" } },
      { code: "value", label: { es: "Value", en: "Value" } },
      { code: "growth", label: { es: "Growth / momentum", en: "Growth / momentum" } },
      { code: "options", label: { es: "Opciones", en: "Options" } },
      { code: "index", label: { es: "Indexados / ETFs", en: "Index funds / ETFs" } },
    ],
  },
  {
    key: "markets",
    multi: true,
    label: { es: "¿Qué mercados operas?", en: "Which markets do you trade?" },
    options: [
      { code: "us", label: { es: "Acciones EE.UU. (SIC)", en: "US stocks" } },
      { code: "bmv", label: { es: "BMV", en: "Mexican stocks (BMV)" } },
      { code: "etfs", label: { es: "ETFs", en: "ETFs" } },
      { code: "crypto", label: { es: "Cripto", en: "Crypto" } },
      { code: "fibras", label: { es: "FIBRAs", en: "FIBRAs" } },
      { code: "cetes", label: { es: "CETES / bonos", en: "CETES / bonds" } },
      { code: "derivatives", label: { es: "Opciones / futuros", en: "Options / futures" } },
    ],
  },
  {
    key: "horizon",
    multi: true,
    label: { es: "¿Cuánto tiempo sueles mantener una posición?", en: "How long do you usually hold a position?" },
    options: [
      { code: "days", label: { es: "Días o semanas", en: "Days or weeks" } },
      { code: "months", label: { es: "Meses", en: "Months" } },
      { code: "years", label: { es: "1 a 5 años", en: "1-5 years" } },
      { code: "decades", label: { es: "5+ años (patrimonio, retiro)", en: "5+ years (wealth, retirement)" } },
    ],
  },
  {
    key: "risk",
    multi: true,
    label: { es: "¿Cómo manejas el riesgo?", en: "How do you manage risk?" },
    options: [
      { code: "stop_always", label: { es: "Stop-loss siempre", en: "Always a stop-loss" } },
      { code: "stop_mental", label: { es: "Stop mental", en: "Mental stops" } },
      { code: "average_down", label: { es: "Promedio a la baja", en: "Average down" } },
      { code: "fixed_size", label: { es: "% fijo por posición", en: "Fixed % per position" } },
      { code: "hedge", label: { es: "Cobertura con opciones", en: "Hedge with options" } },
      { code: "hold", label: { es: "Aguanto la volatilidad", en: "Ride out volatility" } },
    ],
  },
  {
    key: "drawdown",
    multi: false,
    label: { es: "¿Qué caída aguantas en una posición antes de salir?", en: "How big a drop do you take on a position before exiting?" },
    options: [
      { code: "5", label: { es: "Hasta 5%", en: "Up to 5%" } },
      { code: "15", label: { es: "5% a 15%", en: "5-15%" } },
      { code: "30", label: { es: "15% a 30%", en: "15-30%" } },
      { code: "more", label: { es: "Más de 30% si la tesis sigue", en: "Over 30% if the thesis holds" } },
    ],
  },
  {
    key: "portfolio",
    multi: false,
    label: { es: "Tamaño de tu portafolio", en: "Portfolio size" },
    options: [
      { code: "lt50k", label: { es: "Menos de $50 mil", en: "Under $50k MXN" } },
      { code: "50k_500k", label: { es: "$50 mil a $500 mil", en: "$50k-500k MXN" } },
      { code: "500k_5m", label: { es: "$500 mil a $5 millones", en: "$500k-5M MXN" } },
      { code: "gt5m", label: { es: "Más de $5 millones", en: "Over $5M MXN" } },
      { code: "skip", label: { es: "Prefiero no decir", en: "Rather not say" } },
    ],
  },
  {
    key: "monthly",
    multi: false,
    label: { es: "¿Cuánto le metes al mes?", en: "How much do you add each month?" },
    options: [
      { code: "none", label: { es: "No aporto fijo", en: "No fixed amount" } },
      { code: "lt5k", label: { es: "Menos de $5 mil", en: "Under $5k MXN" } },
      { code: "5k_20k", label: { es: "$5 mil a $20 mil", en: "$5k-20k MXN" } },
      { code: "20k_100k", label: { es: "$20 mil a $100 mil", en: "$20k-100k MXN" } },
      { code: "gt100k", label: { es: "Más de $100 mil", en: "Over $100k MXN" } },
      { code: "skip", label: { es: "Prefiero no decir", en: "Rather not say" } },
    ],
  },
  {
    key: "broker",
    multi: true,
    label: { es: "¿Dónde inviertes?", en: "Where do you invest?" },
    options: [
      { code: "gbm", label: { es: "GBM+", en: "GBM+" } },
      { code: "mx_other", label: { es: "Otro broker mexicano", en: "Another Mexican broker" } },
      { code: "ibkr", label: { es: "Interactive Brokers", en: "Interactive Brokers" } },
      { code: "us_other", label: { es: "Fidelity / Schwab / otro", en: "Fidelity / Schwab / other" } },
      { code: "crypto_ex", label: { es: "Bitso / Binance", en: "Bitso / Binance" } },
      { code: "cetes_directo", label: { es: "CETES Directo", en: "CETES Directo" } },
    ],
  },
];

export const ONB = {
  es: {
    hi: (n: string) => `¡Hola, ${n}! Soy Cecil`,
    back: (n: string) => `¡Qué gusto verte de nuevo, ${n}!`,
    intro: "Te ayudo a decidir qué comprar, cuándo y cuánto - con datos reales y palabras claras.",
    introBack: "Cecil 2.0 es completamente nuevo. Tus conversaciones anteriores ya están aquí, y ahora hay mucho más:",
    bullets: [
      "Ideas de inversión con probabilidades calculadas de verdad, entrada, objetivo y stop.",
      "Pregúntame lo que sea: manda capturas de tu portafolio o notas de voz.",
      "Todo en pesos, y el mercado del día en una sola pantalla.",
    ],
    start: "Empezar",
    skip: "Saltar",
    profileTitle: "Cuéntame de ti",
    profileSub: "Así mis recomendaciones son para ti, no para cualquiera. Elige todas las que apliquen; puedes cambiarlo cuando quieras en Ajustes.",
    pickMany: "Elige las que apliquen",
    currency: "Quiero ver los precios en",
    continue: "Continuar",
    saving: "Guardando…",
    tourNext: "Siguiente",
    tourDone: "Listo",
    tourSkip: "Saltar recorrido",
    tour: {
      "today-ideas": ["Las ideas de hoy", "Cada día reviso ~100 acciones y te muestro las que más seguido han ganado. Tócalas para ver el plan completo."],
      "today-pulse": ["El pulso del mercado", "Cómo va todo hoy en un vistazo. Toca cualquier tarjeta y te explico qué está pasando."],
      composer: ["Pregúntame lo que sea", "Escribe, manda una foto de tu portafolio o graba una nota de voz. Te respondo en segundos."],
      inbox: ["Tu bandeja", "Aquí te aviso cuando una respuesta está lista y lo importante que no te quieres perder."],
      "new-chat": ["Conversaciones nuevas", "Empieza una nueva cuando cambies de tema. Recuerdo todas tus conversaciones."],
    } as Record<string, [string, string]>,
    firstTitle: "¿Empezamos?",
    firstSub: "Te propongo una primera pregunta según tu perfil:",
    firstOwn: "Prefiero escribir la mía",
    questions: {
      trading: "Dame 3 ideas de trading para esta semana con entrada, objetivo y stop",
      income: "¿Qué acciones con buenos dividendos me recomiendas hoy?",
      grow: "Quiero invertir a largo plazo: ¿en qué me recomiendas poner mi dinero hoy?",
      learn: "Explícame cómo empezar a invertir con poco dinero desde México",
      sic: "¿Qué acciones de EE.UU. me recomiendas comprar en el SIC hoy?",
      market: "¿Cómo está el mercado hoy y qué debería hacer?",
    },
  },
  en: {
    hi: (n: string) => `Hi ${n}! I'm Cecil`,
    back: (n: string) => `Great to see you again, ${n}!`,
    intro: "I help you decide what to buy, when and how much - with real data and plain words.",
    introBack: "Cecil 2.0 is brand new. Your previous conversations are already here, and there's a lot more:",
    bullets: [
      "Investment ideas with honestly computed odds, entry, target and stop.",
      "Ask me anything: send portfolio screenshots or voice notes.",
      "Prices in your currency, and today's market on one screen.",
    ],
    start: "Start",
    skip: "Skip",
    profileTitle: "Tell me about you",
    profileSub: "So my recommendations fit you, not just anyone. Pick all that apply; you can change this anytime in Settings.",
    pickMany: "Pick all that apply",
    currency: "Show prices in",
    continue: "Continue",
    saving: "Saving…",
    tourNext: "Next",
    tourDone: "Done",
    tourSkip: "Skip tour",
    tour: {
      "today-ideas": ["Today's ideas", "Every day I scan ~100 stocks and show you the ones that won most often. Tap one for the full plan."],
      "today-pulse": ["Market pulse", "How everything is doing today at a glance. Tap any card and I'll explain what's going on."],
      composer: ["Ask me anything", "Type, send a photo of your portfolio or record a voice note. I answer in seconds."],
      inbox: ["Your inbox", "I'll let you know here when an answer is ready and when something matters."],
      "new-chat": ["New conversations", "Start a new one when you switch topics. I keep all your conversations."],
    } as Record<string, [string, string]>,
    firstTitle: "Shall we start?",
    firstSub: "Here's a first question based on your profile:",
    firstOwn: "I'll write my own",
    questions: {
      trading: "Give me 3 trading ideas for this week with entry, target and stop",
      income: "Which good dividend stocks do you recommend today?",
      grow: "I want to invest long term: where should I put my money today?",
      learn: "Explain how to start investing with little money",
      sic: "Which US stocks do you recommend buying today?",
      market: "How is the market today and what should I do?",
    },
  },
};

export function firstQuestions(lang: Lang, answers: Record<string, string[]>): string[] {
  const q = ONB[lang].questions;
  const has = (key: string, ...codes: string[]) => codes.some((c) => answers[key]?.includes(c));
  const out: string[] = [];
  if (has("style", "swing", "day", "options") || has("experience", "pro")) out.push(q.trading);
  if (has("style", "dividends") || has("markets", "fibras")) out.push(q.income);
  if (has("style", "buy_hold", "value", "index") || has("horizon", "years", "decades")) out.push(q.grow);
  if (has("experience", "starting")) out.push(q.learn);
  if (has("broker", "gbm", "mx_other") || has("markets", "us")) out.push(q.sic);
  for (const extra of [q.market, q.trading, q.grow]) if (out.length < 3 && !out.includes(extra)) out.push(extra);
  return out.slice(0, 3);
}
