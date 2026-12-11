"""Today's ideas: four rule-based strategies, one featured per weekday, on ~540 stocks.

Each rule is the one tested in scripts/strategy_lab.py (S&P 500 + Cecil's names, weekly picks
2023-04 .. 2026-09, a stock only counted once it was in the index, exits filled at the open on
gaps). BACKTEST holds that test's numbers so the app shows them as they are - including that
none of them is statistically proven on 3.5 years, and two are marked experimental because
their edge over "any stock with the same plan" is small. Three other strategies tested
(buy-the-dip in an uptrend, gap-ups on volume, low volatility) had no edge and are not used.

Plans scale with each stock's volatility: stop = N x its 14-day average range (2%-25%), target
= a multiple of the stop. 'streak' keeps the original fixed plan (+10% / -5% in 10 days).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

import numpy as np

from cecil import marketstore
from cecil.tools import odds


@dataclass(frozen=True)
class Strategy:
    id: str
    horizon_days: int
    stop_atr: float | None  # stop in multiples of the 14-day ATR (None: fixed plan)
    target_mult: float  # target = this x the stop distance
    experimental: bool


STRATEGIES: dict[str, Strategy] = {
    "momentum": Strategy("momentum", 60, 3.0, 2.0, False),
    "streak": Strategy("streak", 10, None, 2.0, False),
    "highs": Strategy("highs", 20, 2.5, 2.0, True),
    "rebound": Strategy("rebound", 10, 2.0, 1.5, True),
}
ROTATION = ("momentum", "streak", "highs", "rebound")
NAMES = {  # (es, en) - the web has the full copy; these are for the brief
    "momentum": ("momentum de 12 meses", "12-month momentum"),
    "streak": ("racha", "hot streak"),
    "highs": ("máximos de 52 semanas", "52-week highs"),
    "rebound": ("rebote de la semana", "weekly rebound"),
}
RULES = {  # for Cecil's turn notes: why a stock was picked and how the plan exits
    "momentum": "the strongest 12-month gainers (skipping the last month) still above their "
                "200-day average; stop 3x the 14-day average range, target 2x the stop, 60 "
                "trading days",
    "streak": "stocks whose history most often hit +10% before -5% within 10 trading days "
              "(odds tool screen); fixed +10% / -5%, 10 trading days",
    "highs": "stocks within 2% of their 52-week high in an uptrend, strongest 6-month gainers "
             "first; stop 2.5x the 14-day average range, target 2x the stop, 20 trading days "
             "(experimental: small edge in the test)",
    "rebound": "the biggest 5-day losers among the most-traded stocks still above their 200-day "
               "average, a short bounce bet; stop 2x the average range, target 1.5x the stop, "
               "10 trading days (experimental: small edge in the test)",
}


def describe_source(source: str | None) -> str:
    """Where a followed idea came from, in words for Cecil's turn notes."""
    src = source or ""
    sid = src.split(":", 1)[1] if src.startswith("today:") else ""
    if sid in STRATEGIES:
        bt = BACKTEST[sid]
        return (f"Today strategy '{NAMES[sid][1]}' - {RULES[sid]}. Backtest {BACKTEST_PERIOD}: "
                f"{bt['avg_pct']:+.2f}% per trade vs {bt['any_pct']:+.2f}% for any stock with the "
                f"same plan, target first {bt['target_pct']:.0f}%, not statistically proven")
    if src == "today":
        return "Today's ideas (older 'hot streak' screen: +10% / -5% in 10 trading days)"
    if src == "chat":
        return "a plan Cecil made in a chat"
    return "added by the user"


# scripts/strategy_lab.py, point-in-time S&P membership, top 3 picks weekly. Returns are per
# trade over the plan; "any" = the average liquid stock with the same plan the same weeks.
BACKTEST: dict[str, dict[str, Any]] = {
    "momentum": {"avg_pct": 4.27, "any_pct": 1.69, "target_pct": 38.7, "stop_pct": 50.2, "trades": 522},
    "streak": {"avg_pct": 1.00, "any_pct": 0.44, "target_pct": 34.1, "stop_pct": 52.7, "trades": 552},
    "highs": {"avg_pct": 1.15, "any_pct": 0.85, "target_pct": 17.5, "stop_pct": 41.0, "trades": 542},
    "rebound": {"avg_pct": 0.75, "any_pct": 0.45, "target_pct": 13.9, "stop_pct": 23.7, "trades": 552},
}
BACKTEST_PERIOD = "2023-2026"
_EPOCH = date(2026, 1, 5)  # a Monday


def of_day(d: date) -> list[str]:
    """The rotation starting with today's strategy (weekdays only advance it)."""
    weekdays = int(np.busday_count(_EPOCH, d)) if d >= _EPOCH else 0
    k = weekdays % len(ROTATION)
    return list(ROTATION[k:] + ROTATION[:k])


def _features(s: marketstore.Store) -> dict[str, np.ndarray]:
    """Last-day indicators for every ticker (1-D arrays aligned with s.tickers)."""
    c = s.data["Close"].astype(np.float64)
    h, lo, v = (s.data[f].astype(np.float64) for f in ("High", "Low", "Volume"))
    n = len(c)

    def mean_last(x: np.ndarray, k: int) -> np.ndarray:
        return np.nanmean(x[-k:], axis=0) if n >= k else np.full(c.shape[1], np.nan)

    prev = np.vstack([np.full((1, c.shape[1]), np.nan), c[:-1]])
    tr = np.fmax(h - lo, np.fmax(np.abs(h - prev), np.abs(lo - prev)))
    last = c[-1]
    with np.errstate(invalid="ignore", divide="ignore"):
        return {
            "close": last,
            "sma50": mean_last(c, 50),
            "sma200": mean_last(c, 200),
            "atr_pct": mean_last(tr, 14) / last,
            "dollar_vol_m": mean_last(c * v, 20) / 1e6,
            "ret5": last / c[-6] - 1 if n > 6 else np.full_like(last, np.nan),
            "ret126": last / c[-127] - 1 if n > 127 else np.full_like(last, np.nan),
            "mom_12_1": c[-22] / c[-253] - 1 if n > 253 else np.full_like(last, np.nan),
            "high252": np.nanmax(h[-252:], axis=0),
            # a ticker with no close in the last 5 days is delisted or broken: skip it
            "fresh": ~np.isnan(c[-5:]).all(axis=0),
        }


def _plan(st: Strategy, entry: float, atr_pct: float) -> tuple[float, float, float, float]:
    stop = 0.05 if st.stop_atr is None else float(np.clip(st.stop_atr * atr_pct, 0.02, 0.25))
    tgt = 0.10 if st.stop_atr is None else st.target_mult * stop
    return (round(entry * (1 + tgt), 2), round(entry * (1 - stop), 2),
            round(tgt * 100, 1), round(stop * 100, 1))


def picks(strategy_id: str, n: int = 3, store: marketstore.Store | None = None) -> list[dict[str, Any]]:
    """Today's top picks for one strategy (may be fewer than n, or none)."""
    st = STRATEGIES[strategy_id]
    s = store or marketstore.get()
    if s is None:
        return []
    uni = marketstore.universe()
    f = _features(s)
    etf = np.array([uni.get(t, {}).get("sector") == "ETF" for t in s.tickers])
    liquid = f["fresh"] & ~etf & (f["dollar_vol_m"] >= 50) & ~np.isnan(f["atr_pct"])
    uptrend = (f["close"] > f["sma200"]) & (f["sma50"] > f["sma200"])

    if strategy_id == "streak":
        return _streak(n, s, liquid)
    if strategy_id == "momentum":
        mask, key = liquid & (f["close"] > f["sma200"]), f["mom_12_1"]
    elif strategy_id == "highs":
        mask, key = liquid & uptrend & (f["close"] >= 0.98 * f["high252"]), f["ret126"]
    elif strategy_id == "rebound":
        dv = np.where(liquid, f["dollar_vol_m"], np.nan)
        big = f["dollar_vol_m"] >= np.nanquantile(dv, 0.6) if np.isfinite(dv).any() else liquid
        mask, key = liquid & big & (f["close"] > f["sma200"]), -f["ret5"]
    else:
        raise KeyError(strategy_id)
    idx = np.where(mask & np.isfinite(key))[0]
    idx = idx[np.argsort(-key[idx])][:n]
    out = []
    for k in idx:
        entry = round(float(f["close"][k]), 2)
        target, stop, up, down = _plan(st, entry, float(f["atr_pct"][k]))
        out.append({"ticker": s.tickers[k], "name": uni.get(s.tickers[k], {}).get("name"),
                    "entry": entry, "target": target, "stop": stop, "up_pct": up, "down_pct": down,
                    "days": st.horizon_days, "win_pct": BACKTEST[strategy_id]["target_pct"],
                    "signal": _signal(strategy_id, f, k)})
    return out


def _signal(sid: str, f: dict[str, np.ndarray], k: int) -> dict[str, float]:
    """The number that put this stock on the list (shown on the card)."""
    pct = lambda x: round(float(x) * 100, 1)  # noqa: E731
    if sid == "momentum":
        return {"mom_12_1_pct": pct(f["mom_12_1"][k])}
    if sid == "highs":
        return {"from_high_pct": pct(f["close"][k] / f["high252"][k] - 1)}
    return {"ret5_pct": pct(f["ret5"][k])}


def _streak(n: int, s: marketstore.Store, liquid: np.ndarray) -> list[dict[str, Any]]:
    """The original screen (most often +10% before -5% in 10 days), with honest odds."""
    r = odds.screen_trade_setups(10, 10, 5, 15)
    ok = {t for t, good in zip(s.tickers, liquid, strict=True) if good}
    uni = marketstore.universe()
    out = []
    for row in r["top"]:
        if not row["estimate"]["has_edge"] or row["ticker"] not in ok:
            continue
        entry = row["now"]["last_close"]
        out.append({"ticker": row["ticker"], "name": uni.get(row["ticker"], {}).get("name"),
                    "entry": entry, "target": round(entry * 1.10, 2), "stop": round(entry * 0.95, 2),
                    "up_pct": 10.0, "down_pct": 5.0, "days": 10,
                    "win_pct": row["estimate"]["target_first_pct"],
                    "signal": {"history_pct": row["last_2y"]["target_before_stop_pct"]}})
        if len(out) == n:
            break
    return out


def today(d: date) -> dict[str, Any] | None:
    """The featured strategy and its picks; falls through the rotation if one has none."""
    order = of_day(d)
    for sid in order:
        items = picks(sid)
        if items:
            return {"strategy": sid, "experimental": STRATEGIES[sid].experimental,
                    "horizon_days": STRATEGIES[sid].horizon_days, "items": items,
                    "backtest": {**BACKTEST[sid], "period": BACKTEST_PERIOD},
                    "rotation": order}
    return None
