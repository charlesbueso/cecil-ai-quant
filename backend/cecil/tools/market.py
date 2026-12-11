"""Market data via yfinance, with a small in-memory TTL cache and hard timeouts.

Every function is synchronous (yfinance is) - callers run them in a thread.
Returned values are plain dicts of rounded numbers so tool results stay small.
"""

from __future__ import annotations

import math
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from typing import Any

import numpy as np
import pandas as pd

_TICKER_RE = re.compile(r"^[A-Z0-9^][A-Z0-9.\-=^]{0,14}$")
_VALID_PERIODS = ("1mo", "3mo", "6mo", "1y", "2y", "5y", "10y", "ytd", "max")

_cache: dict[tuple[str, ...], tuple[float, Any]] = {}
_cache_lock = threading.Lock()
_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="yf")


class DataError(Exception):
    """Market data couldn't be fetched; message is safe to show the model."""


def wait_for_network(host: str = "query1.finance.yahoo.com", timeout_s: float = 180) -> bool:
    """Block until DNS resolves (or give up). At boot the Pi reaches network-online before
    Tailscale's DNS (100.100.100.100) answers, and every first download used to fail."""
    import socket

    deadline = time.monotonic() + timeout_s
    while True:
        try:
            socket.getaddrinfo(host, 443)
            return True
        except OSError:
            if time.monotonic() >= deadline:
                return False
            time.sleep(5)


def clean_ticker(raw: str) -> str:
    t = (raw or "").strip().upper().replace(" ", "")
    if not _TICKER_RE.match(t):
        raise DataError(f"'{raw}' doesn't look like a ticker symbol.")
    return t


def _cached(key: tuple[str, ...], ttl_s: float, fn, timeout_s: float = 20.0):
    now = time.monotonic()
    with _cache_lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < ttl_s:
            return hit[1]
    fut = _pool.submit(fn)
    try:
        value = fut.result(timeout=timeout_s)
    except FutureTimeout as exc:
        raise DataError("The market data source is slow right now. Try again shortly.") from exc
    with _cache_lock:
        if len(_cache) > 500:  # keep memory bounded on the Pi
            for k in sorted(_cache, key=lambda k: _cache[k][0])[:250]:
                _cache.pop(k, None)
        _cache[key] = (now, value)
    return value


def forget(*prefixes: str) -> None:
    """Drop cached values whose key starts with any of these names (e.g. after new prices)."""
    with _cache_lock:
        for k in [k for k in _cache if k and k[0] in prefixes]:
            _cache.pop(k, None)


def _r(x: Any, nd: int = 2) -> float | None:
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    if math.isnan(f) or math.isinf(f):
        return None
    return round(f, nd)


def _pct(x: Any) -> float | None:
    v = _r(x, 6)
    return None if v is None else round(v * 100, 2)


# ── Raw fetchers ─────────────────────────────────────────────────────


def _info(ticker: str) -> dict[str, Any]:
    import yfinance as yf

    def fetch():
        info = yf.Ticker(ticker).info or {}
        if not info or (info.get("regularMarketPrice") is None and info.get("currentPrice") is None
                        and info.get("navPrice") is None and info.get("previousClose") is None):
            raise DataError(f"No data found for {ticker}. Check the symbol.")
        return info

    return _cached(("info", ticker), 300, fetch)


def history(ticker: str, period: str = "1y", interval: str = "1d") -> pd.DataFrame:
    import yfinance as yf

    if period not in _VALID_PERIODS:
        period = "1y"

    def fetch():
        df = yf.Ticker(ticker).history(period=period, interval=interval, auto_adjust=True)
        if df is None or df.empty:
            raise DataError(f"No price history found for {ticker}.")
        df = df[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"])
        df.index = pd.to_datetime(df.index).tz_localize(None)
        return df

    return _cached(("hist", ticker, period, interval), 900, fetch)


# ── Tool implementations ─────────────────────────────────────────────


def get_quote(ticker: str) -> dict[str, Any]:
    t = clean_ticker(ticker)
    i = _info(t)
    price = i.get("currentPrice") or i.get("regularMarketPrice") or i.get("navPrice")
    prev = i.get("previousClose") or i.get("regularMarketPreviousClose")
    change_pct = ((price / prev) - 1) * 100 if price and prev else None
    return {
        "ticker": t,
        "name": i.get("longName") or i.get("shortName"),
        "currency": i.get("currency"),
        "price": _r(price),
        "change_today_pct": _r(change_pct),
        "day_range": [_r(i.get("dayLow")), _r(i.get("dayHigh"))],
        "52w_range": [_r(i.get("fiftyTwoWeekLow")), _r(i.get("fiftyTwoWeekHigh"))],
        "market_cap": i.get("marketCap"),
        "pe_trailing": _r(i.get("trailingPE")),
        "pe_forward": _r(i.get("forwardPE")),
        "dividend_yield_pct": _r(i.get("dividendYield")),  # yfinance already returns percent
        "sector": i.get("sector"),
        "industry": i.get("industry"),
        "quote_type": i.get("quoteType"),
        "exchange": i.get("exchange"),
    }


def price_stats(ticker: str, period: str = "1y") -> dict[str, Any]:
    t = clean_ticker(ticker)
    df = history(t, period)
    close = df["Close"].astype(float)
    rets = close.pct_change().dropna()
    last = float(close.iloc[-1])

    def ret_over(days: int) -> float | None:
        if len(close) <= days:
            return None
        return _r((last / float(close.iloc[-days - 1]) - 1) * 100)

    drawdown = (close / close.cummax() - 1).min()
    ma50 = close.rolling(50).mean().iloc[-1] if len(close) >= 50 else np.nan
    ma200 = close.rolling(200).mean().iloc[-1] if len(close) >= 200 else np.nan
    high = float(close.max())
    tr = pd.concat([df["High"] - df["Low"], (df["High"] - close.shift()).abs(),
                    (df["Low"] - close.shift()).abs()], axis=1).max(axis=1)
    atr14 = tr.rolling(14).mean().iloc[-1] if len(tr) >= 14 else np.nan
    return {
        "ticker": t,
        "period": period,
        "first_date": str(close.index[0].date()),
        "last_date": str(close.index[-1].date()),
        "last_close": _r(last),
        "return_pct": {
            "1w": ret_over(5), "1m": ret_over(21), "3m": ret_over(63),
            "6m": ret_over(126), "1y": ret_over(252),
            "period": _r((last / float(close.iloc[0]) - 1) * 100),
        },
        "volatility_annual_pct": _r(rets.std() * math.sqrt(252) * 100),
        "max_drawdown_pct": _r(drawdown * 100),
        "below_period_high_pct": _r((last / high - 1) * 100),
        "ma50": _r(ma50), "ma200": _r(ma200),
        "above_ma50": bool(last > ma50) if not np.isnan(ma50) else None,
        "above_ma200": bool(last > ma200) if not np.isnan(ma200) else None,
        "atr14": _r(atr14),
        "avg_daily_dollar_volume": _r((close * df["Volume"]).tail(20).mean(), 0),
    }


def get_fundamentals(ticker: str) -> dict[str, Any]:
    t = clean_ticker(ticker)
    i = _info(t)
    return {
        "ticker": t,
        "name": i.get("longName") or i.get("shortName"),
        "business_summary": (i.get("longBusinessSummary") or "")[:900],
        "employees": i.get("fullTimeEmployees"),
        "valuation": {
            "market_cap": i.get("marketCap"),
            "enterprise_value": i.get("enterpriseValue"),
            "pe_trailing": _r(i.get("trailingPE")),
            "pe_forward": _r(i.get("forwardPE")),
            "peg": _r(i.get("trailingPegRatio") or i.get("pegRatio")),
            "price_to_book": _r(i.get("priceToBook")),
            "price_to_sales": _r(i.get("priceToSalesTrailing12Months")),
            "ev_to_ebitda": _r(i.get("enterpriseToEbitda")),
            "fcf_yield_pct": _r(
                (i["freeCashflow"] / i["marketCap"]) * 100
                if i.get("freeCashflow") and i.get("marketCap") else None
            ),
        },
        "quality": {
            "gross_margin_pct": _pct(i.get("grossMargins")),
            "operating_margin_pct": _pct(i.get("operatingMargins")),
            "profit_margin_pct": _pct(i.get("profitMargins")),
            "return_on_equity_pct": _pct(i.get("returnOnEquity")),
            "return_on_assets_pct": _pct(i.get("returnOnAssets")),
        },
        "growth": {
            "revenue_growth_yoy_pct": _pct(i.get("revenueGrowth")),
            "earnings_growth_yoy_pct": _pct(i.get("earningsGrowth")),
        },
        "balance_sheet": {
            "total_cash": i.get("totalCash"),
            "total_debt": i.get("totalDebt"),
            "debt_to_equity": _r(i.get("debtToEquity")),
            "current_ratio": _r(i.get("currentRatio")),
        },
        "cash_flow": {
            "free_cash_flow": i.get("freeCashflow"),
            "operating_cash_flow": i.get("operatingCashflow"),
        },
        "dividends": {
            "yield_pct": _r(i.get("dividendYield")),
            "payout_ratio_pct": _pct(i.get("payoutRatio")),
        },
        "analysts": {
            "recommendation": i.get("recommendationKey"),
            "target_mean": _r(i.get("targetMeanPrice")),
            "num_analysts": i.get("numberOfAnalystOpinions"),
        },
        "beta": _r(i.get("beta")),
        "next_earnings": _next_earnings(i),
    }


def _next_earnings(i: dict[str, Any]) -> str | None:
    ts = i.get("earningsTimestampStart") or i.get("earningsTimestamp")
    if not ts:
        return None
    try:
        return pd.Timestamp(int(ts), unit="s").strftime("%Y-%m-%d")
    except (ValueError, OverflowError):
        return None


def get_news(ticker: str, limit: int = 8) -> dict[str, Any]:
    import yfinance as yf

    t = clean_ticker(ticker)

    def fetch():
        return yf.Ticker(t).news or []

    raw = _cached(("news", t), 900, fetch)
    items = []
    for n in raw[: max(1, min(limit, 15))]:
        c = n.get("content", n)  # yfinance >=0.2.50 nests under "content"
        url = (c.get("canonicalUrl") or {}).get("url") if isinstance(c.get("canonicalUrl"), dict) \
            else c.get("link")
        items.append({
            "title": c.get("title"),
            "publisher": (c.get("provider") or {}).get("displayName")
            if isinstance(c.get("provider"), dict) else c.get("publisher"),
            "published": c.get("pubDate") or c.get("providerPublishTime"),
            "summary": (c.get("summary") or "")[:300],
            "url": url,
        })
    return {"ticker": t, "articles": items}


_OVERVIEW = {
    "SPY": "S&P 500", "QQQ": "Nasdaq 100", "IWM": "Small caps (Russell 2000)",
    "^VIX": "Volatility index (VIX)", "^TNX": "10-year Treasury yield",
    "GLD": "Gold", "UUP": "US dollar",
}


def market_overview() -> dict[str, Any]:
    rows = []
    for sym, label in _OVERVIEW.items():
        try:
            s = price_stats(sym, "1y")
            rows.append({"symbol": sym, "label": label, "last": s["last_close"],
                         "1w_pct": s["return_pct"]["1w"], "1m_pct": s["return_pct"]["1m"],
                         "1y_pct": s["return_pct"]["1y"], "above_ma200": s["above_ma200"]})
        except DataError as exc:
            rows.append({"symbol": sym, "label": label, "error": str(exc)})
    return {"markets": rows}


def chart_spec(ticker: str, period: str = "6mo", compare_with: list[str] | None = None,
               levels: list[dict[str, Any]] | None = None, title: str | None = None
               ) -> dict[str, Any]:
    """Data for the frontend chart component (TradingView Lightweight Charts)."""
    t = clean_ticker(ticker)
    others = [clean_ticker(c) for c in (compare_with or [])][:4]
    long_range = period in ("2y", "5y", "10y", "max")

    def series_for(sym: str) -> pd.DataFrame:
        df = history(sym, period)
        if long_range:
            df = df.resample("W-FRI").agg({"Open": "first", "High": "max", "Low": "min",
                                           "Close": "last", "Volume": "sum"}).dropna()
        return df

    main = series_for(t)
    if others:
        series = []
        for sym in [t, *others]:
            df = series_for(sym)
            base = float(df["Close"].iloc[0])
            series.append({
                "name": sym, "type": "line",
                "data": [{"time": str(ix.date()), "value": round((float(v) / base - 1) * 100, 2)}
                         for ix, v in df["Close"].items()],
            })
        return {"kind": "compare", "title": title or f"{t} vs {', '.join(others)} ({period})",
                "unit": "%", "series": series, "levels": []}
    data = [{"time": str(ix.date()), "open": round(float(r.Open), 4),
             "high": round(float(r.High), 4), "low": round(float(r.Low), 4),
             "close": round(float(r.Close), 4)} for ix, r in main.iterrows()]
    clean_levels = []
    for lv in (levels or [])[:6]:
        price = _r(lv.get("price"), 4)
        if price is not None:
            clean_levels.append({"label": str(lv.get("label", ""))[:24], "price": price,
                                 "tone": lv.get("tone") if lv.get("tone") in
                                 ("good", "bad", "neutral") else "neutral"})
    return {"kind": "price", "title": title or f"{t} ({period})", "unit": "price",
            "series": [{"name": t, "type": "candles", "data": data}], "levels": clean_levels}
