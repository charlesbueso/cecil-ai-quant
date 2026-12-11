"""Tool definitions sent to Claude, plus the executor that runs them.

The tool list is fixed (same order, same schemas) for every request in every
conversation - preserved thinking requires `tools` to stay unchanged.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from cecil import finance
from cecil.tools import market, odds

_PERIODS = ["1mo", "3mo", "6mo", "1y", "2y", "5y", "10y", "ytd", "max"]


def _obj(props: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": required,
            "additionalProperties": False}


_TICKER = {"type": "string", "description": "Ticker symbol, e.g. AAPL, BRK-B, SPY, ^GSPC."}

CLIENT_TOOLS: list[dict[str, Any]] = [
    {
        "name": "get_quote",
        "description": "Current price, today's move, 52-week range, market cap, P/E and dividend "
                       "yield for one stock, ETF or index.",
        "input_schema": _obj({"ticker": _TICKER}, ["ticker"]),
    },
    {
        "name": "get_price_history",
        "description": "Summary statistics of past prices: returns over 1w/1m/3m/6m/1y, "
                       "volatility, worst drop (max drawdown), 50/200-day averages, average daily "
                       "range (ATR) and trading volume. Use for 'how has it done' questions.",
        "input_schema": _obj({"ticker": _TICKER,
                              "period": {"type": "string", "enum": _PERIODS}},
                             ["ticker", "period"]),
    },
    {
        "name": "get_fundamentals",
        "description": "What the business is and how healthy it is: margins, returns on equity, "
                       "growth, debt, cash flow, valuation multiples, dividends, analyst view and "
                       "next earnings date.",
        "input_schema": _obj({"ticker": _TICKER}, ["ticker"]),
    },
    {
        "name": "get_news",
        "description": "Recent news headlines for a company, with publisher, date and link.",
        "input_schema": _obj({"ticker": _TICKER,
                              "limit": {"type": "integer", "description": "1-15"}},
                             ["ticker", "limit"]),
    },
    {
        "name": "market_overview",
        "description": "Snapshot of the broad market: S&P 500, Nasdaq, small caps, VIX, 10-year "
                       "yield, gold, dollar - recent moves and trend.",
        "input_schema": _obj({}, []),
    },
    {
        "name": "screen_trade_setups",
        "description": "Find the best candidates for a short-term trade. Scans ~100 liquid US "
                       "stocks and ETFs and ranks them by how often, historically, the price hit "
                       "the target (+target_pct within horizon_days trading days) BEFORE the stop "
                       "(-stop_pct). Returns the odds, expected value per trade and current "
                       "momentum for each, plus SPY as a benchmark. Use it whenever the user wants "
                       "picks for a gain within days or weeks. Two weeks = 10 trading days.",
        "input_schema": _obj({
            "horizon_days": {"type": "integer", "description": "Trading days, 2-60."},
            "target_pct": {"type": "number", "description": "Gain target in percent, e.g. 10."},
            "stop_pct": {"type": "number", "description": "Stop-loss in percent, e.g. 5."},
            "top_n": {"type": "integer", "description": "How many candidates to return, 3-15."},
        }, ["horizon_days", "target_pct", "stop_pct", "top_n"]),
    },
    {
        "name": "trade_odds",
        "description": "Odds for one concrete trade plan on one ticker: entry (last close), "
                       "target and stop prices, reward-to-risk, and how often over the last 6 "
                       "months, 2 years and 5 years the target was hit before the stop within the "
                       "horizon, plus the expected value per trade and the best gain the price "
                       "reached within the horizon about one time in three (ignoring the stop). "
                       "Use it to check every pick before recommending it.",
        "input_schema": _obj({
            "ticker": _TICKER,
            "horizon_days": {"type": "integer", "description": "Trading days, 2-60."},
            "target_pct": {"type": "number", "description": "Gain target in percent."},
            "stop_pct": {"type": "number", "description": "Stop-loss in percent."},
        }, ["ticker", "horizon_days", "target_pct", "stop_pct"]),
    },
    {
        "name": "trade_plan",
        "description": "Register ONE recommendation as a structured plan. Call it once for every "
                       "pick you recommend (after checking it with trade_odds), with exactly the "
                       "numbers you give in your answer. Prices in USD. The user gets a card with a "
                       "'Follow this idea' button (alerts when the target or stop is hit), and "
                       "Cecil tracks every plan's outcome for its public track record. For a stock "
                       "you advise against, use action 'avoid' with target 0 and stop 0. A buy is "
                       "refused when its estimated odds don't beat break-even; then fix the plan "
                       "or the pick - never present a refused buy to the user.",
        "input_schema": _obj({
            "ticker": _TICKER,
            "action": {"type": "string", "enum": ["buy", "avoid"]},
            "entry": {"type": "number", "description": "Entry price in USD."},
            "target": {"type": "number", "description": "Target price in USD (0 for avoid)."},
            "stop": {"type": "number", "description": "Stop-loss price in USD (0 for avoid)."},
            "horizon_days": {"type": "integer", "description": "Trading days, 2-260."},
            "conviction": {"type": "string", "enum": ["low", "medium", "high"]},
            "thesis": {"type": "string", "description": "The idea in one plain sentence, max 160 chars."},
        }, ["ticker", "action", "entry", "target", "stop", "horizon_days", "conviction", "thesis"]),
    },
    {
        "name": "show_chart",
        "description": "Show the user an interactive chart in the chat. Either one ticker's price "
                       "(optionally with labelled horizontal levels such as a buy zone or a "
                       "stop) or several tickers compared as % change. Use whenever a picture "
                       "would help a casual investor understand.",
        "input_schema": _obj({
            "ticker": _TICKER,
            "period": {"type": "string", "enum": _PERIODS},
            "compare_with": {"type": "array", "items": {"type": "string"},
                             "description": "Up to 4 other tickers to compare. Empty for none."},
            "levels": {"type": "array", "description": "Horizontal price lines. Empty for none.",
                       "items": _obj({"label": {"type": "string"},
                                      "price": {"type": "number"},
                                      "tone": {"type": "string",
                                               "enum": ["good", "bad", "neutral"]}},
                                     ["label", "price", "tone"])},
            "title": {"type": "string"},
        }, ["ticker", "period", "compare_with", "levels", "title"]),
    },
    {
        "name": "create_alert",
        "description": "Create an alert the user receives in their inbox and as a phone "
                       "notification. kind 'above': when the price rises to `price`; 'below': when "
                       "it falls to `price`; 'news': when there are new headlines about the "
                       "company (batched, at most every 2 hours). The level is in the ticker's own quote "
                       "currency: USD for US listings, MXN for .MX tickers; use 0 for news. "
                       "Lasts 90 days. Use it whenever the user asks to be told/notified/alerted "
                       "('avísame cuando...'). The user sees a card they can cancel.",
        "input_schema": _obj({
            "ticker": _TICKER,
            "kind": {"type": "string", "enum": ["above", "below", "news"]},
            "price": {"type": "number", "description": "Level for above/below in the ticker's quote "
                                                       "currency (MXN for .MX); 0 for news."},
            "note": {"type": "string", "description": "The user's reason in a few words, e.g. "
                                                      "'comprar barato'. Empty if none."},
        }, ["ticker", "kind", "price", "note"]),
    },
    {
        "name": "cancel_alert",
        "description": "Cancel the user's active alerts on a ticker. kind 'any' cancels all of "
                       "them; otherwise only that kind. The user's active alerts are listed in the "
                       "turn notes.",
        "input_schema": _obj({
            "ticker": _TICKER,
            "kind": {"type": "string", "enum": ["any", "above", "below", "news"]},
        }, ["ticker", "kind"]),
    },
]

for _t in CLIENT_TOOLS:
    _t["strict"] = True
    _t["eager_input_streaming"] = True

# Basic web search variant: accepted by Haiku 5.5 and Sonnet/Opus alike, so the
# tool list can stay identical across models within a conversation.
WEB_SEARCH_TOOL: dict[str, Any] = {"type": "web_search_20250305", "name": "web_search",
                                   "max_uses": 3}

ALL_TOOLS: list[dict[str, Any]] = [*CLIENT_TOOLS, WEB_SEARCH_TOOL]

# The owner also gets their private ledger. Kept as a separate, fixed list so each conversation's
# tool list (and its prompt cache) never changes.
_FIN_TOOL = {**finance.TOOL, "eager_input_streaming": True}
OWNER_TOOLS: list[dict[str, Any]] = [*CLIENT_TOOLS, _FIN_TOOL, WEB_SEARCH_TOOL]


def tools_for(user: dict[str, Any]) -> list[dict[str, Any]]:
    return OWNER_TOOLS if user.get("role") == "owner" else ALL_TOOLS


# ── Friendly step labels for the live progress UI ─────────────────────

def step_label(name: str, args: dict[str, Any], lang: str) -> str:
    t = str(args.get("ticker", "")).upper()
    es = lang == "es"
    labels = {
        "get_quote": f"Consultando el precio de {t}" if es else f"Checking {t}'s price",
        "get_price_history": f"Revisando el historial de {t}" if es else f"Looking at {t}'s history",
        "get_fundamentals": f"Leyendo los números del negocio de {t}" if es
        else f"Reading {t}'s business numbers",
        "get_news": f"Buscando noticias de {t}" if es else f"Scanning news on {t}",
        "market_overview": "Mirando el mercado en general" if es else "Looking at the overall market",
        "show_chart": f"Dibujando una gráfica de {t}" if es else f"Drawing a chart of {t}",
        "screen_trade_setups": "Buscando las mejores oportunidades en ~100 acciones" if es
        else "Screening ~100 stocks for the best setups",
        "trade_odds": f"Calculando las probabilidades de {t}" if es else f"Calculating the odds for {t}",
        "trade_plan": f"Armando el plan de {t}" if es else f"Writing the plan for {t}",
        "create_alert": f"Creando tu alerta de {t}" if es else f"Setting up your {t} alert",
        "my_finances": "Revisando tus finanzas" if es else "Checking your finances",
        "cancel_alert": f"Cancelando tu alerta de {t}" if es else f"Cancelling your {t} alert",
        "web_search": "Buscando en la web" if es else "Searching the web",
    }
    return labels.get(name, name)


# ── Execution ─────────────────────────────────────────────────────────


@dataclass
class ToolOutcome:
    content: str
    is_error: bool = False
    ui_events: list[dict[str, Any]] = field(default_factory=list)


def _validate(schema: dict[str, Any], args: Any) -> str | None:
    """Minimal check of the strict schemas above (eager streaming skips server validation)."""
    if not isinstance(args, dict):
        return "Tool input must be a JSON object."
    props = schema.get("properties", {})
    for key in schema.get("required", []):
        if key not in args:
            return f"Missing required field '{key}'."
    for key, val in args.items():
        spec = props.get(key)
        if spec is None:
            return f"Unknown field '{key}'."
        typ = spec.get("type")
        ok = {
            "string": isinstance(val, str), "integer": isinstance(val, int),
            "number": isinstance(val, int | float), "array": isinstance(val, list),
            "object": isinstance(val, dict), None: True,
        }.get(typ, True)
        if not ok:
            return f"Field '{key}' must be of type {typ}."
        if "enum" in spec and val not in spec["enum"]:
            return f"Field '{key}' must be one of {spec['enum']}."
    return None


_SCHEMAS = {t["name"]: t["input_schema"] for t in [*CLIENT_TOOLS, _FIN_TOOL]}

_IMPL: dict[str, Callable[..., Any]] = {
    "get_quote": lambda a: market.get_quote(a["ticker"]),
    "get_price_history": lambda a: market.price_stats(a["ticker"], a["period"]),
    "get_fundamentals": lambda a: market.get_fundamentals(a["ticker"]),
    "get_news": lambda a: market.get_news(a["ticker"], int(a.get("limit") or 8)),
    "market_overview": lambda a: market.market_overview(),
    "screen_trade_setups": lambda a: odds.screen_trade_setups(
        a["horizon_days"], a["target_pct"], a["stop_pct"], int(a.get("top_n") or 8)),
    "trade_odds": lambda a: odds.trade_odds(
        a["ticker"], a["horizon_days"], a["target_pct"], a["stop_pct"]),
}


def _trade_plan(a: dict[str, Any]) -> dict[str, Any]:
    from cecil import ideas, turnlog
    from cecil.db import query_one

    action, entry = a["action"], float(a["entry"])
    target, stop = float(a["target"] or 0), float(a["stop"] or 0)
    horizon = int(a["horizon_days"])
    problem = ideas.validate_plan(action, entry, target, stop, horizon)
    if problem:
        raise market.DataError(problem)
    win = raw = None
    if action == "buy":
        try:
            o = odds.trade_odds(a["ticker"], min(horizon, 60), (target / entry - 1) * 100,
                                (1 - stop / entry) * 100)
        except Exception:
            o = None  # no data to check against: record it, odds unknown
        if o:
            est = o["estimate"]
            if not est["has_edge"]:
                # Backtested: plans below break-even lose money on average. Don't publish them.
                raise market.DataError(
                    f"Not recorded: {a['ticker']} has estimated odds of {est['target_first_pct']}% "
                    f"for this plan, below the {est['break_even_pct']}% it needs to break even "
                    "(stop / (target + stop)). Do not recommend it as a buy. Change the plan "
                    "(a longer horizon, a target closer to what the data supports, a stop that "
                    "fits its volatility) and check it again with trade_odds, pick another "
                    "ticker, or present it as 'wait for a better entry' / avoid.")
            win, raw = est["target_first_pct"], est["raw_history_pct"]
    tid = turnlog.current()
    turn = query_one("SELECT user_id, conversation_id FROM turns WHERE id = ?", (tid,)) if tid else None
    return ideas.create_rec(
        user_id=turn["user_id"] if turn else None,
        conversation_id=turn["conversation_id"] if turn else None, turn_id=tid,
        ticker=a["ticker"], action=action, entry=entry, target=target, stop=stop,
        horizon_days=horizon, conviction=a.get("conviction"), thesis=a.get("thesis"), win_pct=win,
        odds_raw=raw)


def alerts_money(v: float, ccy: str) -> str:
    from cecil import alerts

    return alerts.money(v, ccy)


def _turn_owner() -> tuple[int, int | None]:
    from cecil import turnlog
    from cecil.db import query_one

    tid = turnlog.current()
    turn = query_one("SELECT user_id, conversation_id FROM turns WHERE id = ?", (tid,)) if tid else None
    if not turn:
        raise market.DataError("Alerts can only be created inside a conversation.")
    return turn["user_id"], turn["conversation_id"]


def _my_finances(a: dict[str, Any]) -> dict[str, Any]:
    from cecil.db import query_one

    uid, _ = _turn_owner()
    who = query_one("SELECT role FROM users WHERE id = ?", (uid,))
    if not who or who["role"] != "owner":  # never offered to friends; refuse anyway
        raise market.DataError("This tool is not available.")
    return finance.tool_query(uid, a)


def _create_alert(a: dict[str, Any]) -> dict[str, Any]:
    from cecil import alerts

    uid, cid = _turn_owner()
    return alerts.create(uid, ticker=a["ticker"], kind=a["kind"], price=float(a["price"] or 0),
                         note=a.get("note") or None, source="chat", conversation_id=cid)


def _cancel_alert(a: dict[str, Any]) -> list[dict[str, Any]]:
    from cecil import alerts

    uid, _ = _turn_owner()
    return alerts.cancel_matching(uid, a["ticker"], None if a["kind"] == "any" else a["kind"])


def _case_insensitive_name(name: str) -> str:
    for known in _SCHEMAS:
        if known.lower() == name.lower():
            return known
    return name


async def run_tool(name: str, args: Any) -> ToolOutcome:
    name = _case_insensitive_name(name)
    schema = _SCHEMAS.get(name)
    if schema is None:
        return ToolOutcome(f"Unknown tool '{name}'. Available: {', '.join(_SCHEMAS)}.", True)
    problem = _validate(schema, args)
    if problem:
        return ToolOutcome(json.dumps({"INVALID_INPUT": problem}), True)
    try:
        if name == "trade_plan":
            plan = await asyncio.to_thread(_trade_plan, args)
            return ToolOutcome(
                f"Plan registered as idea #{plan['id']} (shown to the user as a followable card).",
                ui_events=[{"type": "plan", "plan": plan}],
            )
        if name == "my_finances":
            result = await asyncio.to_thread(_my_finances, args)
            return ToolOutcome(json.dumps(result, ensure_ascii=False, default=str))
        if name == "create_alert":
            alert = await asyncio.to_thread(_create_alert, args)
            ccy = alert["currency"]
            lvl = alerts_money(alert["price"], ccy) if alert["price"] else ""
            what = {"above": f"rises to {lvl}", "below": f"falls to {lvl}",
                    "news": "has new headlines"}[alert["kind"]]
            return ToolOutcome(
                f"Alert #{alert['id']} is active: the user will be notified when {alert['ticker']} "
                f"{what} (now {alerts_money(alert['ref_price'], ccy)}). Expires {alert['expires_at'][:10]}. "
                "Shown to the user as a card they can cancel.",
                ui_events=[{"type": "alert", "alert": alert}],
            )
        if name == "cancel_alert":
            gone = await asyncio.to_thread(_cancel_alert, args)
            if not gone:
                return ToolOutcome("No active alert matched; nothing was cancelled.")
            return ToolOutcome(f"Cancelled {len(gone)} alert(s): "
                               + ", ".join(f"#{g['id']} {g['ticker']} {g['kind']}" for g in gone) + ".",
                               ui_events=[{"type": "alert", "alert": g} for g in gone])
        if name == "show_chart":
            spec = await asyncio.to_thread(
                market.chart_spec, args["ticker"], args["period"], args.get("compare_with"),
                args.get("levels"), args.get("title") or None,
            )
            points = sum(len(s["data"]) for s in spec["series"])
            return ToolOutcome(
                f"Chart shown to the user ({spec['title']}, {points} points).",
                ui_events=[{"type": "chart", "chart": spec}],
            )
        result = await asyncio.to_thread(_IMPL[name], args)
        return ToolOutcome(json.dumps(result, default=str, ensure_ascii=False))
    except market.DataError as exc:
        return ToolOutcome(str(exc), True)
    except Exception as exc:  # data source hiccups shouldn't kill the conversation
        return ToolOutcome(f"Data lookup failed: {type(exc).__name__}: {exc}"[:400], True)
