"""Trade setups with historical base rates - every probability comes from price data.

For a target (+X% within N trading days) and a stop (-Y%), walk every past start day
and record what happened first: target hit, stop hit, or neither (time ran out).
Same-day ambiguity (both touched on one day) counts as the stop - conservative.

These are base rates from history, not predictions. They make Cecil's picks
concrete AND honest: "over the last two years this reached +10% within two weeks
before falling 5% in 18% of cases".
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from cecil.tools.market import DataError, _cached, _r, clean_ticker, history

# Liquid, well-known names across styles plus broad/sector ETFs. Big enough to find
# real movers, small enough to download in one batch. Names that stop trading get dropped
# (ROKU: bought by Fox, Nov 2026); Today logs any symbol that returns no data once a day.
UNIVERSE: tuple[str, ...] = (
    # mega / large-cap tech and growth
    "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "AVGO", "AMD", "NFLX", "ORCL",
    "CRM", "ADBE", "INTC", "QCOM", "MU", "AMAT", "LRCX", "KLAC", "ASML", "TSM", "ARM", "ANET",
    "MRVL", "SMCI", "ON", "SHOP", "UBER", "ABNB", "PLTR", "SNOW", "CRWD", "PANW", "NET", "DDOG",
    "ZS", "MDB", "COIN", "HOOD", "SOFI", "PYPL", "RBLX", "DKNG", "MSTR", "APP", "RDDT",
    # higher-volatility / international
    "RIVN", "LCID", "NIO", "BABA", "PDD", "JD", "SE", "MELI", "NU", "ENPH", "FSLR",
    # steady large caps
    "JPM", "BAC", "GS", "MS", "V", "MA", "BRK-B", "UNH", "LLY", "NVO", "JNJ", "PFE", "MRK",
    "ABBV", "KO", "PEP", "COST", "WMT", "HD", "MCD", "NKE", "DIS", "XOM", "CVX", "OXY", "CAT",
    "DE", "BA", "GE", "LMT", "RTX", "AMX",
    # ETFs
    "SPY", "QQQ", "IWM", "DIA", "ARKK", "SMH", "SOXX", "XLE", "XLF", "XLK", "TLT", "GLD", "SLV",
)


def _download_universe() -> dict[str, pd.DataFrame]:
    import yfinance as yf

    def fetch():
        raw = yf.download(list(UNIVERSE), period="2y", interval="1d", auto_adjust=True,
                          group_by="ticker", threads=True, progress=False)
        out: dict[str, pd.DataFrame] = {}
        for t in UNIVERSE:
            try:
                df = raw[t][["High", "Low", "Close", "Volume"]].dropna()
            except KeyError:
                continue
            if len(df) > 250:
                df.index = pd.to_datetime(df.index).tz_localize(None)
                out[t] = df
        if not out:
            raise DataError("Couldn't download market history for the screen.")
        return out

    return _cached(("universe", "2y"), 6 * 3600, fetch, timeout_s=90)


def _outcomes(df: pd.DataFrame, horizon: int, target: float, stop: float) -> dict[str, Any]:
    """Vectorized walk-forward: for each start day, which came first within `horizon` days."""
    close = df["Close"].to_numpy(float)
    high = df["High"].to_numpy(float)
    low = df["Low"].to_numpy(float)
    n = len(close) - horizon
    if n < 60:
        raise DataError("Not enough price history for these odds.")
    first_hit = np.full(n, horizon + 1)
    first_stop = np.full(n, horizon + 1)
    for k in range(1, horizon + 1):
        up = high[k : n + k] / close[:n] - 1 >= target
        dn = low[k : n + k] / close[:n] - 1 <= -stop
        first_hit = np.where((first_hit > horizon) & up, k, first_hit)
        first_stop = np.where((first_stop > horizon) & dn, k, first_stop)
    win = first_hit < first_stop  # strictly before; ties go to the stop
    lose = (first_stop <= first_hit) & (first_stop <= horizon)
    neither = ~win & ~lose
    end_ret = close[horizon : n + horizon] / close[:n] - 1
    neither_ret = float(np.median(end_ret[neither])) if neither.any() else 0.0
    p_win, p_lose, p_neither = float(win.mean()), float(lose.mean()), float(neither.mean())
    # simple expected value per trade if you follow the plan exactly
    ev = p_win * target - p_lose * stop + p_neither * neither_ret
    reached = (np.maximum.reduce([high[k : n + k] for k in range(1, horizon + 1)]) / close[:n] - 1
               >= target)
    return {
        "samples": int(n),
        "target_before_stop_pct": round(p_win * 100, 1),
        "stop_first_pct": round(p_lose * 100, 1),
        "neither_pct": round(p_neither * 100, 1),
        "target_touched_anytime_pct": round(float(reached.mean()) * 100, 1),
        "median_return_if_neither_pct": round(neither_ret * 100, 2),
        "expected_value_per_trade_pct": round(ev * 100, 2),
    }


def _context(df: pd.DataFrame) -> dict[str, Any]:
    close = df["Close"].astype(float)
    last = float(close.iloc[-1])
    tr = pd.concat([df["High"] - df["Low"], (df["High"] - close.shift()).abs(),
                    (df["Low"] - close.shift()).abs()], axis=1).max(axis=1)
    atr = float(tr.rolling(14).mean().iloc[-1])
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean().iloc[-1]
    loss = (-delta.clip(upper=0)).rolling(14).mean().iloc[-1]
    rsi = 100 - 100 / (1 + gain / loss) if loss else 100.0
    sma50 = float(close.rolling(50).mean().iloc[-1])
    sma200 = float(close.rolling(200).mean().iloc[-1])
    dollar_vol = float((close * df["Volume"]).tail(20).mean())
    return {
        "last_close": _r(last),
        "as_of": str(df.index[-1].date()),
        "return_20d_pct": _r((last / float(close.iloc[-21]) - 1) * 100),
        "return_60d_pct": _r((last / float(close.iloc[-61]) - 1) * 100),
        "above_50d_avg": last > sma50,
        "above_200d_avg": last > sma200,
        "rsi_14": _r(rsi, 1),
        "atr_14_pct": _r(atr / last * 100),
        "avg_dollar_volume_20d_musd": _r(dollar_vol / 1e6, 0),
    }


def _check(horizon_days: int, target_pct: float, stop_pct: float) -> tuple[int, float, float]:
    h = int(horizon_days)
    if not 2 <= h <= 60:
        raise DataError("horizon_days must be between 2 and 60 trading days.")
    if not 0.5 <= float(target_pct) <= 100 or not 0.5 <= float(stop_pct) <= 50:
        raise DataError("target_pct must be 0.5-100 and stop_pct 0.5-50.")
    return h, float(target_pct) / 100, float(stop_pct) / 100


def screen_trade_setups(horizon_days: int, target_pct: float, stop_pct: float,
                        top_n: int = 8) -> dict[str, Any]:
    """Rank the universe by how often the target was hit before the stop."""
    h, tgt, stp = _check(horizon_days, target_pct, stop_pct)
    data = _download_universe()
    rows = []
    for t, df in data.items():
        try:
            ctx = _context(df)
            if (ctx["avg_dollar_volume_20d_musd"] or 0) < 50:  # skip thinly traded
                continue
            full = _outcomes(df, h, tgt, stp)
            recent = _outcomes(df.tail(126 + h), h, tgt, stp)  # ~last 6 months
        except (DataError, ValueError, ZeroDivisionError):
            continue
        score = 0.5 * full["target_before_stop_pct"] + 0.5 * recent["target_before_stop_pct"]
        rows.append({"ticker": t, "score": round(score, 1),
                     "last_2y": full, "last_6m": {k: recent[k] for k in (
                         "target_before_stop_pct", "stop_first_pct",
                         "expected_value_per_trade_pct")},
                     "now": ctx})
    if not rows:
        raise DataError("The screen found no candidates with enough data.")
    rows.sort(key=lambda r: r["score"], reverse=True)
    spy = next((r for r in rows if r["ticker"] == "SPY"), None)
    return {
        "setup": {"horizon_trading_days": h, "target_pct": target_pct, "stop_pct": stop_pct},
        "method": "Walk-forward over ~2 years of daily prices: for every start day, did the "
                  "price reach the target before the stop within the horizon? Same-day "
                  "ties count as the stop. Score = average of the 2-year and 6-month rates. "
                  "Historical base rates, not predictions.",
        "universe_size": len(rows),
        "top": rows[: max(1, min(int(top_n), 15))],
        "benchmark_spy": spy,
    }


def trade_odds(ticker: str, horizon_days: int, target_pct: float, stop_pct: float
               ) -> dict[str, Any]:
    """Odds and price levels for one concrete trade plan."""
    t = clean_ticker(ticker)
    h, tgt, stp = _check(horizon_days, target_pct, stop_pct)
    df = history(t, "5y")
    if len(df) < 200:
        raise DataError(f"Not enough history for {t}.")
    ctx = _context(df)
    two_y = df.tail(504 + h)
    last = float(df["Close"].iloc[-1])
    out = {
        "ticker": t,
        "plan": {
            "entry": _r(last),
            "target_price": _r(last * (1 + tgt)),
            "stop_price": _r(last * (1 - stp)),
            "reward_to_risk": _r(tgt / stp),
            "horizon_trading_days": h,
        },
        "odds_last_2y": _outcomes(two_y, h, tgt, stp),
        "odds_last_6m": _outcomes(df.tail(126 + h), h, tgt, stp),
        "now": ctx,
    }
    if len(df) > 900:
        out["odds_last_5y"] = _outcomes(df, h, tgt, stp)
    # what target would historically have hit about 1 time in 3 (a realistic alternative)
    close = df["Close"].to_numpy(float)[-(504 + h):]
    high = df["High"].to_numpy(float)[-(504 + h):]
    n = len(close) - h
    max_up = np.maximum.reduce([high[k : n + k] for k in range(1, h + 1)]) / close[:n] - 1
    # ignores the stop on purpose: "how far did it usually get at its best"
    out["max_gain_reached_one_in_three_ignoring_stop_pct"] = _r(
        float(np.quantile(max_up, 2 / 3)) * 100)
    out["method"] = ("Walk-forward over daily prices; same-day ties count as the stop. "
                     "Historical base rates, not predictions.")
    if math.isnan(last):
        raise DataError(f"Bad price data for {t}.")
    return out
