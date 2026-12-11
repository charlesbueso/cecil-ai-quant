"""Price and news alerts.

- above / below: fires once when the price touches the level. Checked every few minutes on
  5-minute bars that start after the alert was made, so a touch between checks still counts.
- news: announces new headlines about the company, at most once every 2 hours, one
  notification per headline (up to 3) that opens the article itself.
Alerts expire after 90 days. A fired price alert links to My ideas, where one tap asks Cecil
about it (nothing is spent until the user asks), and then moves to the archive there.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

from cecil import db, notifications
from cecil.tools.market import DataError, _cached, clean_ticker

log = logging.getLogger(__name__)
NY = ZoneInfo("America/New_York")
KINDS = ("above", "below", "news")
LIFETIME_DAYS = 90
MAX_ACTIVE = 30  # per user
NEWS_EVERY = timedelta(hours=2)
NEWS_PER_BATCH = 3
CHECK_EVERY_S = 180


def _now() -> datetime:
    return datetime.now(UTC)


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _ts(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def quote_ccy(ticker: str) -> str:
    """Levels are in the currency the ticker trades in: pesos on the BMV (.MX), dollars otherwise."""
    return "MXN" if ticker.upper().endswith(".MX") else "USD"


def money(v: float, ccy: str) -> str:
    return f"${v:,.2f}" + (" MXN" if ccy == "MXN" else "")


def public(row: dict[str, Any]) -> dict[str, Any]:
    keys = ("id", "kind", "ticker", "price", "ref_price", "note", "status", "created_at",
            "expires_at", "triggered_at", "trigger_price", "last_price", "news_count")
    return {**{k: row.get(k) for k in keys}, "currency": quote_ccy(row["ticker"])}


# ── Prices ───────────────────────────────────────────────────────────


def price_now(ticker: str) -> float:
    """Latest trade price (cached for a minute)."""
    import yfinance as yf

    def fetch() -> float:
        px = None
        try:
            px = yf.Ticker(ticker).fast_info.get("last_price")
        except Exception:
            px = None
        if not px:
            hist = yf.Ticker(ticker).history(period="5d", interval="1d")
            if hist.empty:
                raise DataError(f"No price found for {ticker}. Check the symbol.")
            px = float(hist["Close"].iloc[-1])
        return float(px)

    return _cached(("alert-px", ticker), 60, fetch)


def _bars(tickers: list[str]) -> dict[str, pd.DataFrame]:
    """5-minute bars for the last few days, indexed in UTC."""
    import yfinance as yf

    def fetch() -> dict[str, pd.DataFrame]:
        raw = yf.download(tickers, period="5d", interval="5m", auto_adjust=True,
                          group_by="ticker", threads=True, progress=False)
        out = {}
        for t in tickers:
            try:
                df = raw[t][["High", "Low", "Close"]].dropna()
            except KeyError:
                continue
            idx = pd.to_datetime(df.index)
            df.index = idx.tz_localize("UTC") if idx.tz is None else idx.tz_convert("UTC")
            out[t] = df
        return out

    return _cached(("alert-bars", ",".join(sorted(tickers))), CHECK_EVERY_S - 30, fetch,
                   timeout_s=90)


# ── Creating, cancelling, reading ────────────────────────────────────


def create(user_id: int, *, ticker: str, kind: str, price: float | None = None,
           note: str | None = None, source: str = "chat",
           conversation_id: int | None = None) -> dict[str, Any]:
    if kind not in KINDS:
        raise DataError("kind must be 'above', 'below' or 'news'.")
    t = clean_ticker(ticker)
    active = db.query_one("SELECT COUNT(*) n FROM alerts WHERE user_id = ? AND status = 'active'",
                          (user_id,))
    if active and active["n"] >= MAX_ACTIVE:
        raise DataError(f"The user already has {MAX_ACTIVE} active alerts; cancel one first.")
    now_px = price_now(t)
    level = None
    ccy = quote_ccy(t)
    if kind != "news":
        level = float(price or 0)
        if level <= 0:
            raise DataError(f"A price alert needs a positive price level in {ccy}.")
        now_s, lvl_s = money(now_px, ccy), money(level, ccy)
        if not 0.2 <= level / now_px <= 5:
            raise DataError(f"{t} trades at {now_s}; {lvl_s} is implausibly far. "
                            f"Check the level ({t} is quoted in {ccy}).")
        if kind == "above" and level <= now_px:
            raise DataError(f"{t} is already at {now_s}, at or above {lvl_s}. "
                            "Use 'below' or a higher level.")
        if kind == "below" and level >= now_px:
            raise DataError(f"{t} is already at {now_s}, at or below {lvl_s}. "
                            "Use 'above' or a lower level.")
    dup = db.query_one("SELECT * FROM alerts WHERE user_id = ? AND ticker = ? AND kind = ? AND "
                       "status = 'active' AND (price IS ? OR abs(price - ?) < 0.005)",
                       (user_id, t, kind, level, level or 0))
    if dup:
        return public(dup)
    seen = _news_keys(t) if kind == "news" else []
    aid = db.execute(
        "INSERT INTO alerts (user_id, kind, ticker, price, ref_price, note, source, "
        "conversation_id, expires_at, last_price, seen_news) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (user_id, kind, t, level, now_px, (note or "").strip()[:140] or None, source,
         conversation_id, _iso(_now() + timedelta(days=LIFETIME_DAYS)), now_px,
         json.dumps(seen)))
    return public(db.query_one("SELECT * FROM alerts WHERE id = ?", (aid,)))  # type: ignore[arg-type]


def cancel(user_id: int, alert_id: int) -> dict[str, Any]:
    row = db.query_one("SELECT * FROM alerts WHERE id = ? AND user_id = ?", (alert_id, user_id))
    if not row:
        raise DataError("Alert not found.")
    if row["status"] == "active":
        db.execute("UPDATE alerts SET status = 'cancelled' WHERE id = ?", (alert_id,))
    else:  # a finished alert: remove it from the list
        db.execute("DELETE FROM alerts WHERE id = ?", (alert_id,))
    return {**public(row), "status": "cancelled"}


def cancel_matching(user_id: int, ticker: str, kind: str | None = None) -> list[dict[str, Any]]:
    t = clean_ticker(ticker)
    rows = db.query("SELECT * FROM alerts WHERE user_id = ? AND ticker = ? AND status = 'active'"
                    + (" AND kind = ?" if kind else ""), (user_id, t, kind) if kind else (user_id, t))
    for r in rows:
        db.execute("UPDATE alerts SET status = 'cancelled' WHERE id = ?", (r["id"],))
    return [{**public(r), "status": "cancelled"} for r in rows]


def for_user(user_id: int) -> list[dict[str, Any]]:
    rows = db.query("SELECT * FROM alerts WHERE user_id = ? AND (status = 'active' OR "
                    "COALESCE(triggered_at, created_at) >= ?) ORDER BY (status = 'active') DESC, "
                    "COALESCE(triggered_at, created_at) DESC LIMIT 100",
                    (user_id, _iso(_now() - timedelta(days=30))))
    return [public(r) for r in rows if r["status"] != "cancelled"]


def turn_note(user_id: int) -> str:
    rows = db.query("SELECT * FROM alerts WHERE user_id = ? AND status = 'active' ORDER BY id",
                    (user_id,))
    if not rows:
        return "The user has no active alerts."
    parts = []
    for r in rows:
        lvl = money(r["price"], quote_ccy(r["ticker"])) if r["price"] else ""
        what = {"above": f"rises to {lvl}", "below": f"falls to {lvl}",
                "news": "has new headlines"}[r["kind"]]
        parts.append(f"#{r['id']} {r['ticker']} {what}" + (f" ({r['note']})" if r["note"] else ""))
    return "The user's active alerts: " + "; ".join(parts) + "."


# ── Monitoring ───────────────────────────────────────────────────────


def _user(uid: int) -> dict[str, Any] | None:
    return db.query_one("SELECT id, lang, currency FROM users WHERE id = ? AND disabled = 0", (uid,))


def _usd(user: dict[str, Any], usd: float, ccy: str = "USD") -> str:
    from cecil import today

    if ccy == "MXN":
        return f"${usd:,.2f} MXN"
    s = f"${usd:,.2f} USD"
    fx = today.usd_mxn() if (user.get("currency") or "MXN") == "MXN" else None
    return f"{s} (≈ ${usd * fx:,.0f} MXN)" if fx else s


def _fire_price(r: dict[str, Any], px: float) -> None:
    user = _user(r["user_id"])
    if not user:
        return
    es = (user.get("lang") or "es") == "es"
    up = r["kind"] == "above"
    ccy = quote_ccy(r["ticker"])
    lvl = money(r["price"], ccy)
    if es:
        title = f"🔔 {r['ticker']} {'subió' if up else 'bajó'} a {lvl}"
        body = f"Tocó {_usd(user, px, ccy)}."
        body += f" Tu nota: “{r['note']}”." if r["note"] else ""
        body += " Toca para ver la alerta y preguntarle a Cecil si es buena entrada."
    else:
        title = f"🔔 {r['ticker']} {'rose' if up else 'fell'} to {lvl}"
        body = f"It touched {_usd(user, px, ccy)}."
        body += f" Your note: “{r['note']}”." if r["note"] else ""
        body += " Tap to see the alert and ask Cecil if it's a good entry."
    notifications.notify(r["user_id"], "price", title, body, f"/ideas/?alert={r['id']}")


def check_prices(now: datetime | None = None) -> int:
    """Fire every active above/below alert whose level was touched. Returns how many fired."""
    now = now or _now()
    rows = db.query("SELECT * FROM alerts WHERE status = 'active' AND kind IN ('above','below')")
    if not rows:
        return 0
    try:
        bars = _bars(sorted({r["ticker"] for r in rows}))
    except Exception as exc:
        log.warning("alerts: price download failed: %s", exc)
        return 0
    fired = 0
    for r in rows:
        df = bars.get(r["ticker"])
        if df is None or df.empty:
            continue
        after = df[df.index >= pd.Timestamp(_ts(r["created_at"]))]
        last = float(df["Close"].iloc[-1])
        hit = None
        if not after.empty:
            # The first bar that reached the level. If it gapped through, the price it
            # actually traded at (its low / high) is what the user would have seen.
            if r["kind"] == "above" and float(after["High"].max()) >= r["price"]:
                hit = max(r["price"], float(after[after["High"] >= r["price"]]["Low"].iloc[0]))
            elif r["kind"] == "below" and float(after["Low"].min()) <= r["price"]:
                hit = min(r["price"], float(after[after["Low"] <= r["price"]]["High"].iloc[0]))
        if hit is not None:
            db.execute("UPDATE alerts SET status = 'triggered', triggered_at = ?, trigger_price = ?, "
                       "last_price = ?, checked_at = ? WHERE id = ? AND status = 'active'",
                       (_iso(now), round(hit, 4), last, _iso(now), r["id"]))
            _fire_price(r, hit)
            fired += 1
        else:
            db.execute("UPDATE alerts SET last_price = ?, checked_at = ? WHERE id = ?",
                       (last, _iso(now), r["id"]))
    return fired


def article_link(article: dict[str, Any]) -> str | None:
    """The article's own URL, if it's a plain web link (never javascript: or similar)."""
    from urllib.parse import urlparse

    url = (article.get("url") or "").strip()
    u = urlparse(url)
    return url if u.scheme in ("http", "https") and u.netloc and len(url) <= 2000 else None


def _key(item: dict[str, Any]) -> str:
    return hashlib.sha256((item.get("url") or item.get("title") or "").encode()).hexdigest()[:16]


_SUFFIXES = {"inc", "corp", "corporation", "co", "company", "ltd", "plc", "sa", "sab", "de", "cv",
             "nv", "ag", "se", "holdings", "holding", "group", "the", "class", "and", "etf", "trust"}


def _fold(text: str) -> str:
    """Lowercase without accents: 'América Móvil' -> 'america movil'."""
    import unicodedata

    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).lower()


def _about(ticker: str, name: str | None, article: dict[str, Any]) -> bool:
    """Is a headline really about this company? Yahoo mixes in roundups and passing mentions."""
    import re

    head = f"{article.get('title') or ''} {(article.get('summary') or '')[:160]}"
    bare = ticker.split("-")[0].split(".")[0]
    word = rf"\b{re.escape(bare)}\b"
    if re.search(rf"\({re.escape(bare)}\)", head) or (len(bare) >= 3 and re.search(word, head)):
        return True
    words = [w for w in re.findall(r"[a-z0-9]+", _fold(name or "")) if w not in _SUFFIXES and len(w) >= 4]
    if not words:
        return False
    key = max(words, key=len)
    return re.search(rf"\b{re.escape(key)}", _fold(head)) is not None


def _news_items(ticker: str) -> list[dict[str, Any]]:
    from cecil.tools import market

    try:
        info = market._info(ticker)
        name = info.get("shortName") or info.get("longName")
    except Exception:
        name = None
    return [a for a in market.get_news(ticker, 15)["articles"]
            if a.get("title") and _about(ticker, name, a)]


def _news_keys(ticker: str) -> list[str]:
    try:
        return [_key(a) for a in _news_items(ticker)]
    except Exception:
        return []


def check_news(now: datetime | None = None) -> int:
    """Announce new headlines for active news alerts (batched, max once per 2 h per alert)."""
    now = now or _now()
    rows = db.query("SELECT * FROM alerts WHERE status = 'active' AND kind = 'news'")
    sent = 0
    for r in rows:
        if r["last_news_at"] and now - _ts(r["last_news_at"]) < NEWS_EVERY:
            continue
        try:
            items = _news_items(r["ticker"])
        except Exception as exc:
            log.warning("alerts: news for %s failed: %s", r["ticker"], exc)
            continue
        seen = set(json.loads(r["seen_news"] or "[]"))
        fresh = [a for a in items if _key(a) not in seen]
        if not fresh:
            continue
        user = _user(r["user_id"])
        if user:
            # One notification per headline, opening the article itself (newest last so it
            # lands on top of the inbox). Capped so a busy news day can't flood the phone.
            # A headline Yahoo gives no usable URL for says so, instead of opening the alert.
            for a in reversed(fresh[:NEWS_PER_BATCH]):
                link = article_link(a)
                body = " · ".join(x for x in (
                    a.get("publisher"),
                    None if link else ("sin enlace a la nota" if user.get("lang") == "es"
                                       else "no link to the article")) if x)
                notifications.notify(r["user_id"], "news", f"📰 {r['ticker']}: {a['title']}"[:200],
                                     body, link)
            sent += 1
        keys = list(dict.fromkeys([*(_key(a) for a in fresh), *json.loads(r["seen_news"] or "[]")]))
        db.execute("UPDATE alerts SET seen_news = ?, last_news_at = ?, checked_at = ?, "
                   "news_count = news_count + ? WHERE id = ?",
                   (json.dumps(keys[:80]), _iso(now), _iso(now), len(fresh), r["id"]))
    return sent


def expire(now: datetime | None = None) -> int:
    now = now or _now()
    rows = db.query("SELECT id FROM alerts WHERE status = 'active' AND expires_at <= ?", (_iso(now),))
    for r in rows:
        db.execute("UPDATE alerts SET status = 'expired' WHERE id = ?", (r["id"],))
    return len(rows)


def _market_open(now: datetime) -> bool:
    ny = now.astimezone(NY)
    return ny.weekday() < 5 and (9, 30) <= (ny.hour, ny.minute) < (16, 5)


def _crypto_active() -> bool:
    return bool(db.query_one("SELECT 1 FROM alerts WHERE status = 'active' AND kind != 'news' "
                             "AND ticker LIKE '%-USD' LIMIT 1"))


def _loop() -> None:
    from cecil.tools.market import wait_for_network

    wait_for_network()
    last_slow = 0.0
    while True:
        now = _now()
        slow_due = time.monotonic() - last_slow > 900
        try:
            if _market_open(now) or _crypto_active() or slow_due:
                check_prices(now)
            if slow_due:
                check_news(now)
                expire(now)
                last_slow = time.monotonic()
        except Exception:
            log.exception("alerts: check failed")
        time.sleep(CHECK_EVERY_S)


_started = False


def start_background() -> None:
    global _started
    if not _started:
        _started = True
        threading.Thread(target=_loop, name="alerts", daemon=True).start()
