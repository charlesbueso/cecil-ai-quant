// Thin client for the Cecil API (FastAPI on the Pi / localhost).
// Auth is a bearer token kept in localStorage; there are no cookies.

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "").replace(
  /\/$/,
  "",
);

const TOKEN_KEY = "cecil.token";

export function getToken(): string | null {
  return typeof window === "undefined" ? null : localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null) {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

// ── Types (mirror backend/cecil/api/app.py and engine/turn.py) ───────

export type Lang = "en" | "es";

export interface Budget {
  spent_usd: number;
  cap_usd: number | null;
}

export interface Me {
  id: number;
  email: string;
  display_name: string;
  role: "owner" | "friend";
  lang: Lang;
  created_at: string;
  budget: Budget;
  unread: number;
  currency: "MXN" | "USD";
  onboarded: boolean;
  from_v1: boolean;
  fx_usdmxn: number | null;
}

export interface AdminUser extends Omit<Me, "budget" | "unread" | "fx_usdmxn"> {
  disabled: boolean;
  monthly_cap_usd: number | null;
  spent_this_month_usd: number;
  has_password: boolean;
  last_active: string | null;
  access_request_id: number | null;
}

export interface AuditEvent {
  id: number;
  at: string;
  action: string;
  actor: string | null;
  actor_id: number | null;
  target: string;
  ip: string;
  detail: string;
}

export interface AuditLog {
  events: AuditEvent[];
  failed_logins_24h: number;
}

export interface AccessLink {
  url: string;
  display_name: string;
  first_time: boolean;
  lang: Lang;
  valid_hours: number;
}

export interface ConversationSummary {
  id: number;
  title: string | null;
  lang: Lang;
  created_at: string;
  updated_at: string;
}

export interface Step {
  id: string;
  label: string;
  status: "running" | "done" | "error";
  ms?: number;
}

export interface ChartPoint {
  time: string;
  value?: number;
  open?: number;
  high?: number;
  low?: number;
  close?: number;
}

export interface ChartSpec {
  kind: "price" | "compare";
  title: string;
  unit: "price" | "%";
  series: { name: string; type: "candles" | "line"; data: ChartPoint[] }[];
  levels: { label: string; price: number; tone: "good" | "bad" | "neutral" }[];
}

export interface Idea {
  id: number;
  kind: "rec" | "follow";
  rec_id: number | null;
  source: string;
  ticker: string;
  action: "buy" | "avoid";
  entry: number;
  target: number | null;
  stop: number | null;
  horizon_days: number;
  conviction: "low" | "medium" | "high" | null;
  thesis: string | null;
  win_pct: number | null;
  created_at: string;
  expires_at: string;
  status: "open" | "target" | "stop" | "expired" | "closed";
  closed_at: string | null;
  close_price: number | null;
  last_price: number | null;
  best_price: number | null;
  worst_price: number | null;
  return_pct: number | null;
  spy_return_pct: number | null;
}

export interface IdeaStats {
  open: number;
  closed: number;
  targets: number;
  stops: number;
  expired: number;
  win_rate_pct: number | null;
  /** Average of the odds quoted for these same closed plans (target before stop). */
  expected_target_pct: number | null;
  avg_return_pct: number | null;
  avg_vs_spy_pct: number | null;
}

export interface Alert {
  id: number;
  kind: "above" | "below" | "news";
  ticker: string;
  price: number | null;
  ref_price: number | null;
  note: string | null;
  status: "active" | "triggered" | "cancelled" | "expired";
  created_at: string;
  expires_at: string;
  triggered_at: string | null;
  trigger_price: number | null;
  last_price: number | null;
  news_count: number;
  /** Levels are in the ticker's own currency: MXN for .MX tickers, USD otherwise. */
  currency: "USD" | "MXN";
}

// ── Mis finanzas (owner only) ──

export interface FinDoc {
  id: number;
  filename: string;
  kind: "sat" | "fidelity" | "statement" | "acuse" | "jstock" | "unknown";
  size: number;
  status: "processing" | "done" | "error";
  entries: number;
  skipped: number;
  note: string | null;
  period: string | null;
  created_at: string;
  duplicate?: boolean;
}

export interface FinFact {
  id: number;
  label: string;
  amount: number | null;
  currency: "MXN" | "USD";
  frequency: "monthly" | "yearly" | "once" | "none";
  starts_on: string | null;
  ends_on: string | null;
  note: string | null;
}

export interface FinSummary {
  year: number;
  years: number[];
  rfc: string | null;
  totals: Record<string, number>;
  months: ({ month: string } & Record<string, number>)[];
  coverage: {
    source: string;
    account: string | null;
    currency: string;
    n: number;
    first: string;
    last: string;
  }[];
  facts: FinFact[];
  entries: number;
  returns: FinReturn[];
  returns_missing: string[];
  realized: {
    lots: {
      sold: string;
      ticker: string;
      units: number;
      bought: string;
      cost: number;
      proceeds: number;
      gain: number;
      status: "confirmed" | "before_fidelity" | "not_in_fidelity";
    }[];
    sales_without_cost: {
      date: string;
      ticker: string | null;
      units: number;
      proceeds: number;
    }[];
  };
}

export interface FinReturn {
  period: string; // "2025-05" or "anual"
  tipo: string;
  filed_at: string;
  isr_a_pagar: number;
  iva_a_pagar: number;
  isr_a_favor: number;
  iva_a_favor: number;
  total_a_pagar: number;
  operacion: string;
}

export interface FinEntry {
  id: number;
  source: "sat" | "fidelity" | "bank";
  account: string | null;
  date: string;
  kind: string;
  amount: number;
  currency: string;
  counterparty: string | null;
  rfc: string | null;
  description: string | null;
  category: string | null;
  ticker: string | null;
  quantity: number | null;
}

export interface Clarify {
  question: string;
  options: string[];
}

export interface Message {
  id: number | string;
  role: "user" | "assistant";
  created_at?: string;
  text: string;
  attachments?: string[];
  charts?: ChartSpec[];
  plans?: Idea[];
  alerts?: Alert[];
  steps?: Step[];
  route?: string;
  model?: string | null;
  cost_usd?: number;
  clarify?: Clarify;
  // Client-only: shown for a turn finished in this tab (not stored by the server).
  notices?: string[];
  error?: string | null;
}

export interface Conversation {
  id: number;
  title: string | null;
  lang: Lang;
  messages: Message[];
}

export interface Notification {
  id: number;
  user_id: number;
  kind: string;
  title: string;
  body: string;
  link: string | null;
  read_at: string | null;
  created_at: string;
}

export type TurnEvent =
  | {
      type: "step";
      id: string;
      label: string;
      status: Step["status"];
      ms?: number;
    }
  | {
      type: "route";
      route: string;
      label: string;
      eta_s: number;
      model: string | null;
    }
  | { type: "thinking"; delta: string }
  | { type: "text"; delta: string }
  | { type: "chart"; chart: ChartSpec }
  | { type: "plan"; plan: Idea }
  | { type: "alert"; alert: Alert }
  | { type: "clarify"; question: string; options: string[] }
  | { type: "notice"; message: string }
  | { type: "error"; message: string }
  | { type: "ping" }
  | {
      type: "done";
      message_id: number | null;
      conversation_id: number;
      title: string;
      cost_usd: number;
    };

export interface PulseItem {
  symbol: string;
  label_en: string;
  label_es: string;
  last: number;
  change_pct: number;
  month_pct: number;
  spark: number[];
}

export interface Mover {
  ticker: string;
  last: number;
  change_pct: number;
}

export type StrategyId = "momentum" | "streak" | "highs" | "rebound";

export interface Setup {
  ticker: string;
  name: string | null;
  entry: number;
  target: number;
  stop: number;
  up_pct: number;
  down_pct: number;
  days: number;
  /** streak: honest estimate for this stock; others: the strategy's backtested target-first rate */
  win_pct: number;
  /** the number that put it on the list: mom_12_1_pct, from_high_pct, ret5_pct or history_pct */
  signal: Partial<Record<"mom_12_1_pct" | "from_high_pct" | "ret5_pct" | "history_pct", number>>;
}

export interface TodaySetups {
  strategy: StrategyId;
  experimental: boolean;
  horizon_days: number;
  items: Setup[];
  backtest: { avg_pct: number; any_pct: number; target_pct: number; stop_pct: number; trades: number; period: string };
  /** today's strategy first, then the coming days' */
  rotation: StrategyId[];
}

export interface Headline {
  title: string;
  publisher: string | null;
  published: string | null;
  summary: string;
  url: string;
  ticker: string | null;
}

export interface Today {
  ready: boolean;
  updated_at: string | null;
  pulse: PulseItem[];
  movers: { up: Mover[]; down: Mover[] };
  news: Headline[];
  setups: TodaySetups | null;
  tip: string;
  fx_usdmxn: number | null;
}

export type CostParts = Record<
  | "output"
  | "cache_write"
  | "cache_read"
  | "input"
  | "search"
  | "other"
  | "thinking",
  number
> & { cache_savings?: number };

export interface AnalyticsTurn {
  id: number;
  conversation_id: number | null;
  message_id: number | null;
  who?: string;
  status: string;
  route: string | null;
  model: string | null;
  rounds: number;
  ms: number | null;
  cost_usd: number;
  started_at: string;
}

export interface Analytics {
  days: number;
  totals: {
    cost_usd: number;
    answers: number;
    turns: number;
    calls: number;
    avg_cost_per_answer_usd: number;
    median_seconds: number | null;
    p90_seconds: number | null;
    cache_savings_usd: number;
    month_to_date_usd: number;
    projected_month_usd: number;
    tokens: Record<
      | "input_tokens"
      | "output_tokens"
      | "cache_write_tokens"
      | "cache_read_tokens",
      number
    >;
    avg_context_tokens: number;
    max_context_tokens: number;
  };
  cost_parts: CostParts;
  status: Record<string, number>;
  by_purpose: {
    purpose: string;
    calls: number;
    cost_usd: number;
    output_tokens: number;
  }[];
  by_model: {
    model: string;
    calls: number;
    cost_usd: number;
    output_tokens: number;
  }[];
  by_route: {
    route: string;
    turns: number;
    cost_usd: number;
    avg_cost_usd: number;
    avg_seconds: number;
    avg_rounds: number;
  }[];
  by_user: {
    user_id: number | null;
    who: string;
    role: string | null;
    cost_usd: number;
    answers: number;
    turns: number;
    avg_cost_usd: number;
    top_route: string | null;
    last_active: string | null;
    share_pct: number;
  }[];
  daily: {
    date: string;
    by_user: Record<string, number>;
    cost_usd: number;
    answers: number;
  }[];
  tools: {
    tool: string;
    calls: number;
    turns: number;
    avg_turn_cost_usd: number;
  }[];
  costliest: AnalyticsTurn[];
  insights: string[];
}

export interface AnalyticsUser {
  user: {
    id: number;
    display_name: string;
    email: string;
    role: string;
  } | null;
  conversations: {
    id: number;
    title: string | null;
    updated_at: string;
    turns: number;
    answers: number;
    cost_usd: number;
    avg_ms: number;
  }[];
  cost_parts: CostParts;
  cost_usd: number;
}

export interface AnalyticsCall {
  purpose: string;
  model: string;
  input_tokens: number;
  output_tokens: number;
  cache_write_tokens: number;
  cache_read_tokens: number;
  web_searches: number;
  cost_usd: number;
  ms: number | null;
  thinking_chars: number | null;
  text_chars: number | null;
  created_at: string;
}

export interface AnalyticsPlan {
  ticker: string;
  action: string | null;
  entry: number;
  target: number;
  stop: number;
  horizon_days: number | null;
  win_pct: number | null;
  conviction: string | null;
  status: string | null;
  return_pct: number | null;
}

export interface AnalyticsConversation {
  conversation: {
    id: number;
    title: string | null;
    user_id: number;
    who: string;
  } | null;
  turns: (AnalyticsTurn & {
    tools: string[];
    question: string;
    answer: string;
    plans: AnalyticsPlan[];
    calls: AnalyticsCall[];
    cost_parts: CostParts;
    answer_chars: number;
    question_chars: number;
  })[];
  cost_usd: number;
}

// ── Errors ───────────────────────────────────────────────────────────

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

/** The server could not be reached at all (Pi off, Wi-Fi down, tunnel down). */
export class OfflineError extends Error {
  constructor() {
    super("offline");
  }
}

type Listener = (status: number) => void;
const authListeners = new Set<Listener>();
/** Called on any 401 so the app can drop the session and show the login page. */
export function onAuthFailure(fn: Listener) {
  authListeners.add(fn);
  return () => {
    authListeners.delete(fn);
  };
}

async function raw(
  path: string,
  init: RequestInit = {},
  auth = true,
): Promise<Response> {
  const headers = new Headers(init.headers);
  const token = getToken();
  if (auth && token) headers.set("Authorization", `Bearer ${token}`);
  if (
    init.body &&
    !(init.body instanceof FormData) &&
    !headers.has("Content-Type")
  ) {
    headers.set("Content-Type", "application/json");
  }
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { ...init, headers });
  } catch (err) {
    if ((err as Error)?.name === "AbortError" || (err as Error)?.name === "TimeoutError") throw err;
    throw new OfflineError();
  }
  if (!res.ok) {
    let detail = res.statusText || `Error ${res.status}`;
    try {
      const body = await res.json();
      if (typeof body?.detail === "string") detail = body.detail;
      else if (Array.isArray(body?.detail))
        detail = body.detail[0]?.msg ?? detail;
    } catch {
      /* not JSON */
    }
    if (res.status === 401 && auth && token)
      authListeners.forEach((fn) => fn(401));
    throw new ApiError(res.status, detail);
  }
  return res;
}

async function json<T>(
  path: string,
  init: RequestInit = {},
  auth = true,
): Promise<T> {
  const res = await raw(path, init, auth);
  return (await res.json()) as T;
}

const body = (data: unknown) => JSON.stringify(data);

// ── Server-Sent Events over fetch (EventSource can't POST or send headers) ──

export async function* readSSE<T>(
  res: Response,
  signal?: AbortSignal,
): AsyncGenerator<T> {
  if (!res.body) return;
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  try {
    while (true) {
      if (signal?.aborted) return;
      const { value, done } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
      let idx: number;
      while ((idx = buf.indexOf("\n\n")) >= 0) {
        const chunk = buf.slice(0, idx);
        buf = buf.slice(idx + 2);
        const data = chunk
          .split("\n")
          .filter((l) => l.startsWith("data:"))
          .map((l) => l.slice(5).trimStart())
          .join("\n");
        if (!data) continue;
        try {
          yield JSON.parse(data) as T;
        } catch {
          /* ignore malformed chunk */
        }
      }
    }
  } finally {
    reader.releaseLock();
  }
}

// ── Endpoints ────────────────────────────────────────────────────────

export const api = {
  health: () =>
    json<{ status: string; version: string; time: string }>(
      "/api/health",
      {},
      false,
    ),

  login: (email: string, password: string) =>
    json<{ token: string; user: Me }>(
      "/api/auth/login",
      { method: "POST", body: body({ email, password }) },
      false,
    ),
  logout: () =>
    json<{ status: string }>("/api/auth/logout", { method: "POST" }),
  checkInvite: (token: string) =>
    json<{ valid: boolean; role: string; note: string }>(
      `/api/auth/invite/${encodeURIComponent(token)}`,
      {},
      false,
    ),
  acceptInvite: (data: {
    token: string;
    email: string;
    password: string;
    display_name: string;
    lang: Lang;
  }) =>
    json<{ token: string; user: Me }>(
      "/api/auth/accept-invite",
      { method: "POST", body: body(data) },
      false,
    ),
  checkReset: (token: string) =>
    json<{ display_name: string; email: string; first_time: boolean }>(
      `/api/auth/reset/${encodeURIComponent(token)}`,
      {},
      false,
    ),
  resetPassword: (token: string, password: string, email?: string) =>
    json<{ token: string; user: Me }>(
      "/api/auth/reset",
      { method: "POST", body: body({ token, password, email: email || null }) },
      false,
    ),
  recover: (email: string) =>
    json<{ status: string }>(
      "/api/auth/recover",
      { method: "POST", body: body({ email }) },
      false,
    ),
  changePassword: (current: string, next: string) =>
    json<{ status: string }>("/api/me/password", {
      method: "POST",
      body: body({ current, new: next }),
    }),
  changeEmail: (email: string, password: string) =>
    json<Me>("/api/me/email", {
      method: "POST",
      body: body({ email, password }),
    }),
  logoutAll: () =>
    json<{ status: string }>("/api/me/logout-all", { method: "POST" }),

  me: () => json<Me>("/api/me"),
  patchMe: (data: {
    lang?: Lang;
    display_name?: string;
    currency?: "MXN" | "USD";
    onboarded?: boolean;
  }) => json<Me>("/api/me", { method: "PATCH", body: body(data) }),
  profile: () => json<{ answers: Record<string, string[]> }>("/api/me/profile"),
  saveProfile: (answers: Record<string, string[]>) =>
    json<{ answers: Record<string, string[]> }>("/api/me/profile", {
      method: "PUT",
      body: body({ answers }),
    }),

  conversations: () => json<ConversationSummary[]>("/api/conversations"),
  conversation: (id: number) => json<Conversation>(`/api/conversations/${id}`),
  renameConversation: (id: number, title: string) =>
    json(`/api/conversations/${id}`, {
      method: "PATCH",
      body: body({ title }),
    }),
  deleteConversation: (id: number) =>
    json(`/api/conversations/${id}`, { method: "DELETE" }),

  chat: (
    data: {
      conversation_id: number | null;
      text: string;
      attachments: string[];
      deep_dive: boolean;
    },
    signal?: AbortSignal,
  ) => raw("/api/chat", { method: "POST", body: body(data), signal }),

  upload: (file: File | Blob, name = "image") => {
    const fd = new FormData();
    fd.append("file", file, (file as File).name ?? name);
    return json<{ id: string; mime: string; size: number }>("/api/uploads", {
      method: "POST",
      body: fd,
      signal: AbortSignal.timeout(90_000), // never leave the composer spinning forever
    });
  },
  uploadBlob: (id: string) =>
    raw(`/api/uploads/${encodeURIComponent(id)}`).then((r) => r.blob()),
  transcribe: (audio: Blob, lang: Lang) => {
    const fd = new FormData();
    const ext = audio.type.includes("mp4")
      ? "m4a"
      : audio.type.includes("ogg")
        ? "ogg"
        : "webm";
    fd.append("file", audio, `voice.${ext}`);
    fd.append("lang", lang);
    return json<{ text: string }>("/api/transcribe", {
      method: "POST",
      body: fd,
    });
  },

  today: () => json<Today>("/api/today"),
  ideas: () =>
    json<{ ideas: Idea[]; stats: IdeaStats; followed_rec_ids: number[] }>(
      "/api/ideas",
    ),
  followIdea: (data: {
    rec_id?: number;
    ticker?: string;
    entry?: number;
    target?: number;
    stop?: number;
    horizon_days?: number;
    win_pct?: number | null;
    source?: "today" | `today:${StrategyId}` | "chat" | "manual";
  }) => json<Idea>("/api/ideas/follow", { method: "POST", body: body(data) }),
  unfollowIdea: (id: number) =>
    json<{ status: string }>(`/api/ideas/${id}`, { method: "DELETE" }),
  trackRecord: () =>
    json<{
      stats: IdeaStats;
      recent: {
        ticker: string;
        status: string;
        return_pct: number | null;
        spy_return_pct: number | null;
        created_at: string;
        closed_at: string | null;
        win_pct: number | null;
        horizon_days: number;
      }[];
    }>("/api/track-record"),

  alerts: () => json<Alert[]>("/api/alerts"),
  createAlert: (data: {
    ticker: string;
    kind: Alert["kind"];
    price?: number | null;
    note?: string;
  }) => json<Alert>("/api/alerts", { method: "POST", body: body(data) }),
  cancelAlert: (id: number) =>
    json<Alert>(`/api/alerts/${id}`, { method: "DELETE" }),

  financeFiles: () => json<FinDoc[]>("/api/finance/files"),
  financeUpload: (files: File[]) => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f, f.name));
    return json<
      (FinDoc | { filename: string; status: "error"; note: string })[]
    >("/api/finance/files", {
      method: "POST",
      body: fd,
    });
  },
  financeDeleteFile: (id: number) =>
    json<{ status: string }>(`/api/finance/files/${id}`, { method: "DELETE" }),
  financeSummary: (year?: number) =>
    json<FinSummary>(`/api/finance/summary${year ? `?year=${year}` : ""}`),
  financeEntries: (p: {
    q?: string;
    source?: string;
    limit?: number;
    offset?: number;
  }) => {
    const qs = new URLSearchParams();
    Object.entries(p).forEach(
      ([k, v]) => v !== undefined && v !== "" && qs.set(k, String(v)),
    );
    return json<{ total: number; items: FinEntry[] }>(
      `/api/finance/entries?${qs}`,
    );
  },
  financeAddFact: (
    f: Omit<FinFact, "id" | "note" | "ends_on"> & { note?: string },
  ) => json<FinFact>("/api/finance/facts", { method: "POST", body: body(f) }),
  financeDeleteFact: (id: number) =>
    json<{ status: string }>(`/api/finance/facts/${id}`, { method: "DELETE" }),

  notifications: (before?: number) =>
    json<{ items: Notification[]; unread: number }>(
      `/api/notifications${before ? `?before=${before}` : ""}`,
    ),
  markRead: (ids?: number[]) =>
    json<{ unread: number }>("/api/notifications/read", {
      method: "POST",
      body: body({ ids: ids ?? null }),
    }),
  notificationStream: (signal: AbortSignal) =>
    raw("/api/notifications/stream", { signal }),

  // Owner only
  makeInvite: (note: string, role: "friend" | "owner" = "friend") =>
    json<{ url: string }>("/api/admin/invites", {
      method: "POST",
      body: body({ role, note }),
    }),
  adminUsers: () =>
    json<{
      users: AdminUser[];
      friends: { spent_usd: number; default_cap_usd: number };
    }>("/api/admin/users"),
  adminPatchUser: (
    id: number,
    data: { monthly_cap_usd?: number; disabled?: boolean },
  ) => json(`/api/admin/users/${id}`, { method: "PATCH", body: body(data) }),
  adminResetLink: (id: number) =>
    json<AccessLink>(`/api/admin/users/${id}/reset`, { method: "POST" }),
  accessRequests: () =>
    json<
      {
        id: number;
        user_id: number;
        email: string;
        created_at: string;
        display_name: string;
      }[]
    >("/api/admin/access-requests"),
  audit: () => json<AuditLog>("/api/admin/audit"),
  analytics: (days: number) =>
    json<Analytics>(`/api/admin/analytics?days=${days}`),
  analyticsUser: (id: number, days: number) =>
    json<AnalyticsUser>(`/api/admin/analytics/users/${id}?days=${days}`),
  analyticsConversation: (id: number) =>
    json<AnalyticsConversation>(`/api/admin/analytics/conversations/${id}`),
  adminUsage: () =>
    json<{
      month_start: string;
      rows: {
        who: string;
        purpose: string;
        model: string;
        calls: number;
        cost_usd: number;
      }[];
    }>("/api/admin/usage"),
};
