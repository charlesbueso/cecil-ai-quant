"""Trade ideas: Cecil's recommendations (its track record) and the ideas users follow.

- Every plan Cecil recommends in chat is stored as kind='rec' (shadow picks included),
  so its hit rate is measured honestly, whether or not anyone follows it.
- A user can follow a rec (or one of Today's ideas): kind='follow', with inbox alerts.
- monitor() runs every ~10 minutes: daily bars after the entry day decide what happened
  first. Same-day target+stop counts as the stop (conservative, like the odds screen).
"""

from __future__ import annotations

import logging
import math
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

from cecil import db, notifications
from cecil.tools.market import DataError, _cached, clean_ticker

log = logging.getLogger(__name__)
NY = ZoneInfo("America/New_York")


def _now() -> datetime:
    return datetime.now(UTC)


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _ts(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def _expiry(horizon_days: int) -> str:
    # trading days -> calendar days (5 trading days a week), plus a day of slack
    return _iso(_now() + timedelta(days=math.ceil(horizon_days * 7 / 5) + 1))


def _last_close(ticker: str) -> float | None:
    from cecil.tools import market

    try:
        return float(market.history(ticker, "1mo")["Close"].iloc[-1])
    except Exception:
        return None


def public(row: dict[str, Any]) -> dict[str, Any]:
    keys = ("id", "kind", "rec_id", "source", "ticker", "action", "entry", "target", "stop",
            "horizon_days", "conviction", "thesis", "win_pct", "created_at", "expires_at",
            "status", "closed_at", "close_price", "last_price", "best_price", "worst_price",
            "spy_entry", "spy_close")
    out = {k: row.get(k) for k in keys}
    px = row.get("close_price") or row.get("last_price")
    out["return_pct"] = round((px / row["entry"] - 1) * 100, 2) if px and row["entry"] else None
    if row.get("spy_entry") and (row.get("spy_close") or row.get("status") == "open"):
        spy_now = row.get("spy_close")
        out["spy_return_pct"] = round((spy_now / row["spy_entry"] - 1) * 100, 2) if spy_now else None
    else:
        out["spy_return_pct"] = None
    return out


# ── Creating ─────────────────────────────────────────────────────────


def validate_plan(action: str, entry: float, target: float, stop: float, horizon: int) -> str | None:
    if action not in ("buy", "avoid"):
        return "action must be 'buy' or 'avoid'."
    if not entry or entry <= 0:
        return "entry must be a positive price in USD."
    if not 2 <= int(horizon) <= 260:
        return "horizon_days must be 2-260 trading days."
    if action == "buy":
        if not (stop and target and stop < entry < target):
            return "For a buy plan: stop < entry < target (prices in USD)."
        if target / entry - 1 > 2 or 1 - stop / entry > 0.6:
            return "Target or stop is implausibly far from entry; check the numbers."
    return None


def create_rec(*, user_id: int | None, conversation_id: int | None, turn_id: int | None,
               ticker: str, action: str, entry: float, target: float | None, stop: float | None,
               horizon_days: int, conviction: str | None, thesis: str | None,
               win_pct: float | None, odds_raw: float | None = None,
               source: str = "chat") -> dict[str, Any]:
    t = clean_ticker(ticker)
    rid = db.execute(
        "INSERT INTO ideas (kind, user_id, conversation_id, turn_id, source, ticker, action, entry, "
        "target, stop, horizon_days, conviction, thesis, win_pct, odds_raw, expires_at, last_price, "
        "spy_entry) VALUES ('rec',?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (user_id, conversation_id, turn_id, source, t, action, entry, target or None, stop or None,
         int(horizon_days), conviction, (thesis or "")[:200], win_pct, odds_raw,
         _expiry(int(horizon_days)), entry, _last_close("SPY")))
    return public(db.query_one("SELECT * FROM ideas WHERE id = ?", (rid,)))  # type: ignore[arg-type]


def record_today(strategy_id: str, items: list[dict[str, Any]]) -> int:
    """Put the ideas Today shows into the track record (once per open idea per strategy)."""
    source, made = f"today:{strategy_id}", 0
    for it in items:
        if db.query_one("SELECT 1 FROM ideas WHERE kind = 'rec' AND source = ? AND ticker = ? "
                        "AND status = 'open'", (source, it["ticker"])):
            continue
        create_rec(user_id=None, conversation_id=None, turn_id=None, ticker=it["ticker"],
                   action="buy", entry=it["entry"], target=it["target"], stop=it["stop"],
                   horizon_days=it["days"], conviction=None, thesis=f"Today: {strategy_id}",
                   win_pct=it.get("win_pct"), source=source)
        made += 1
    return made


def follow(user_id: int, *, rec_id: int | None = None, ticker: str | None = None,
           entry: float | None = None, target: float | None = None, stop: float | None = None,
           horizon_days: int = 10, win_pct: float | None = None, source: str = "today"
           ) -> dict[str, Any]:
    if rec_id:
        rec = db.query_one("SELECT * FROM ideas WHERE id = ? AND kind = 'rec'", (rec_id,))
        if not rec:
            raise DataError("That idea doesn't exist.")
        existing = db.query_one("SELECT * FROM ideas WHERE kind = 'follow' AND user_id = ? AND "
                                "rec_id = ? AND status = 'open'", (user_id, rec_id))
        if existing:
            return public(existing)
        ticker, entry, target, stop = rec["ticker"], rec["entry"], rec["target"], rec["stop"]
        horizon_days, win_pct, source = rec["horizon_days"], rec["win_pct"], "chat"
    t = clean_ticker(ticker or "")
    problem = validate_plan("buy", entry or 0, target or 0, stop or 0, horizon_days)
    if problem:
        raise DataError(problem)
    existing = db.query_one("SELECT * FROM ideas WHERE kind = 'follow' AND user_id = ? AND "
                            "ticker = ? AND status = 'open'", (user_id, t))
    if existing and not rec_id:
        return public(existing)
    fid = db.execute(
        "INSERT INTO ideas (kind, user_id, rec_id, source, ticker, action, entry, target, stop, "
        "horizon_days, win_pct, expires_at, last_price, spy_entry) "
        "VALUES ('follow',?,?,?,?,'buy',?,?,?,?,?,?,?,?)",
        (user_id, rec_id, source, t, entry, target, stop, int(horizon_days), win_pct,
         _expiry(int(horizon_days)), entry, _last_close("SPY")))
    return public(db.query_one("SELECT * FROM ideas WHERE id = ?", (fid,)))  # type: ignore[arg-type]


def unfollow(user_id: int, idea_id: int) -> None:
    row = db.query_one("SELECT * FROM ideas WHERE id = ? AND kind = 'follow' AND user_id = ?",
                       (idea_id, user_id))
    if not row:
        raise DataError("Idea not found.")
    if row["status"] == "open":
        db.execute("UPDATE ideas SET status = 'closed', closed_at = ?, close_price = last_price, "
                   "spy_close = ? WHERE id = ?", (_iso(_now()), _last_close("SPY"), idea_id))
    else:
        db.execute("DELETE FROM ideas WHERE id = ?", (idea_id,))


# ── Reading ──────────────────────────────────────────────────────────


def _stats(rows: list[dict[str, Any]]) -> dict[str, Any]:
    closed = [public(r) for r in rows if r["status"] in ("target", "stop", "expired", "closed")
              and r["action"] == "buy"]
    rets = [r["return_pct"] for r in closed if r["return_pct"] is not None]
    vs = [r["return_pct"] - r["spy_return_pct"] for r in closed
          if r["return_pct"] is not None and r["spy_return_pct"] is not None]
    wins = [r for r in closed if (r["return_pct"] or 0) > 0]
    odds = [r["win_pct"] for r in closed if r["win_pct"] is not None]
    return {
        "open": sum(1 for r in rows if r["status"] == "open"),
        "closed": len(closed),
        "targets": sum(1 for r in closed if r["status"] == "target"),
        "stops": sum(1 for r in closed if r["status"] == "stop"),
        "expired": sum(1 for r in closed if r["status"] in ("expired", "closed")),
        "win_rate_pct": round(len(wins) / len(closed) * 100, 1) if closed else None,
        # what the quoted odds said to expect for these same plans (target before stop)
        "expected_target_pct": round(sum(odds) / len(odds), 1) if odds else None,
        "avg_return_pct": round(sum(rets) / len(rets), 2) if rets else None,
        "avg_vs_spy_pct": round(sum(vs) / len(vs), 2) if vs else None,
    }


def for_user(user_id: int) -> dict[str, Any]:
    rows = db.query("SELECT * FROM ideas WHERE kind = 'follow' AND user_id = ? "
                    "ORDER BY (status = 'open') DESC, created_at DESC LIMIT 200", (user_id,))
    return {"ideas": [public(r) for r in rows], "stats": _stats(rows),
            "followed_rec_ids": [r["rec_id"] for r in rows if r["rec_id"] and r["status"] == "open"]}


def track_record() -> dict[str, Any]:
    """Cecil's public record: every 'buy' plan it recommended, followed or not. No user data."""
    rows = db.query("SELECT * FROM ideas WHERE kind = 'rec' AND action = 'buy' "
                    "ORDER BY created_at DESC LIMIT 1000")
    recent = [{k: p[k] for k in ("ticker", "status", "return_pct", "spy_return_pct", "created_at",
                                 "closed_at", "win_pct", "horizon_days", "source")}
              for p in (public(r) for r in rows if r["status"] != "open")][:20]
    by_source: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        by_source.setdefault(r["source"] or "chat", []).append(r)
    return {"stats": _stats(rows), "recent": recent,
            "by_source": {k: _stats(v) for k, v in sorted(by_source.items())}}


FOLLOW_RULE = (
    "Following an idea is paper tracking only: it does NOT mean the user bought the stock. Never "
    "assume they hold a position, never search their finances for it, and say 'el plan' / 'la "
    "idea' (not 'tu posición') unless they tell you in this conversation that they bought, and "
    "at what price. When they ask how a followed idea is going, answer from these numbers and "
    "the strategy behind it (the rules it was picked by and its exits), check today's price, and "
    "say whether the plan still holds. Do not record a new plan for the same ticker unless they "
    "ask for one.")


def turn_note(user_id: int) -> str:
    """The user's followed ideas, for Cecil's turn notes."""
    from cecil import strategies

    rows = db.query("SELECT * FROM ideas WHERE kind = 'follow' AND user_id = ? AND "
                    "(status = 'open' OR closed_at >= ?) ORDER BY created_at DESC LIMIT 12",
                    (user_id, _iso(_now() - timedelta(days=10))))
    if not rows:
        return "The user follows no trade ideas."
    parts = []
    for r in rows:
        p = public(r)
        src, thesis = r["source"], None
        if r["rec_id"]:  # followed from a plan card: the plan's own origin and thesis
            rec = db.query_one("SELECT source, thesis FROM ideas WHERE id = ?", (r["rec_id"],))
            if rec:
                src, thesis = rec["source"], rec["thesis"]
        how = strategies.describe_source(src)
        if thesis and not (src or "").startswith("today"):
            how += f" (thesis: {thesis})"
        state = ("open" if r["status"] == "open"
                 else f"closed {r['status']} on {(r['closed_at'] or '')[:10]}")
        now = f", last ${r['last_price']:.2f} ({p['return_pct']:+.1f}%)" if (
            r["last_price"] and p["return_pct"] is not None) else ""
        parts.append(
            f"- {r['ticker']} #{r['id']}: followed {r['created_at'][:10]}, entry "
            f"${r['entry']:.2f}, target ${r['target']:.2f}, stop ${r['stop']:.2f}, "
            f"{r['horizon_days']} trading days (ends ~{r['expires_at'][:10]}){now}; {state}. "
            f"Source: {how}.")
    return "Trade ideas the user follows (USD):\n" + "\n".join(parts) + "\n" + FOLLOW_RULE


# ── Monitoring ───────────────────────────────────────────────────────


def _bars(tickers: list[str], since: datetime) -> dict[str, pd.DataFrame]:
    import yfinance as yf

    key = ("ideas-bars", ",".join(sorted(tickers)), since.strftime("%Y-%m-%d"))

    def fetch():
        raw = yf.download(tickers, start=(since - timedelta(days=3)).strftime("%Y-%m-%d"),
                          interval="1d", auto_adjust=True, group_by="ticker", threads=True,
                          progress=False)
        out = {}
        for t in tickers:
            try:
                df = raw[t][["Open", "High", "Low", "Close"]].dropna()
            except KeyError:
                continue
            df.index = pd.to_datetime(df.index).tz_localize(None)
            out[t] = df
        return out

    return _cached(key, 540, fetch, timeout_s=120)


def _money(user: dict[str, Any], usd: float, fx: float | None) -> str:
    if (user.get("currency") or "MXN") == "MXN" and fx:
        return f"${usd * fx:,.0f} MXN"
    return f"${usd:,.2f}"


def _alert(row: dict[str, Any], event: str, ret: float) -> None:
    from cecil import today

    user = db.query_one("SELECT * FROM users WHERE id = ?", (row["user_id"],))
    if not user:
        return
    es = (user.get("lang") or "es") == "es"
    t = row["ticker"]
    fx = today.usd_mxn()
    px = _money(user, row["close_price"] or row["last_price"] or row["entry"], fx)
    titles = {
        "target": (f"🎯 {t} llegó a tu objetivo ({ret:+.1f}%)", f"🎯 {t} hit your target ({ret:+.1f}%)"),
        "stop": (f"🛑 {t} tocó tu stop ({ret:+.1f}%)", f"🛑 {t} hit your stop ({ret:+.1f}%)"),
        "expired": (f"⏱ Tu idea en {t} terminó ({ret:+.1f}%)", f"⏱ Your {t} idea ended ({ret:+.1f}%)"),
        "half": (f"📈 {t} va {ret:+.1f}%: a medio camino de tu objetivo",
                 f"📈 {t} is {ret:+.1f}%: halfway to your target"),
    }
    bodies = {
        "target": ("Cerró la idea en " + px + ". ¿Quieres que te dé el siguiente plan?",
                   "The idea closed at " + px + ". Want the next plan?"),
        "stop": ("Salió en " + px + ". El riesgo estaba definido desde la entrada; así funciona.",
                 "It exited at " + px + ". The risk was set before entry; that's the plan working."),
        "expired": ("Se acabó el plazo. Precio final " + px + ".", "Time's up. Final price " + px + "."),
        "half": ("Precio actual " + px + ". Puedes subir tu stop a la entrada para no perder.",
                 "Now at " + px + ". You could move your stop to entry to lock in no loss."),
    }
    title, body = (titles[event][0], bodies[event][0]) if es else (titles[event][1], bodies[event][1])
    notifications.notify(row["user_id"], "idea", title, body, f"/ideas/?id={row['id']}")


def monitor() -> int:
    """Update every open idea. Returns how many changed status."""
    rows = db.query("SELECT * FROM ideas WHERE status = 'open'")
    if not rows:
        return 0
    since = min(_ts(r["created_at"]) for r in rows)
    tickers = sorted({r["ticker"] for r in rows} | {"SPY"})
    try:
        bars = _bars(tickers, since)
    except Exception as exc:
        log.warning("ideas monitor: price download failed: %s", exc)
        return 0
    spy = bars.get("SPY")
    spy_last = float(spy["Close"].iloc[-1]) if spy is not None and len(spy) else None
    changed = 0
    now = _now()
    for r in rows:
        df = bars.get(r["ticker"])
        if df is None or df.empty:
            continue
        entry_day = _ts(r["created_at"]).astimezone(NY).date()
        after = df[df.index.date > entry_day]
        last = float(df["Close"].iloc[-1])
        status, close_price, exit_day = "open", None, None
        best, worst = r["best_price"] or r["entry"], r["worst_price"] or r["entry"]
        for day, bar in after.iterrows():
            op, hi, lo = float(bar["Open"]), float(bar["High"]), float(bar["Low"])
            best, worst = max(best, hi), min(worst, lo)
            if r["action"] != "buy" or not (r["target"] and r["stop"]):
                continue
            # The price it really traded at: a gap through the level fills at the open.
            if lo <= r["stop"]:
                status, close_price, exit_day = "stop", min(r["stop"], op), day
                break
            if hi >= r["target"]:
                status, close_price, exit_day = "target", max(r["target"], op), day
                break
        if status == "open" and now >= _ts(r["expires_at"]):
            status, close_price = "expired", last
        fields: dict[str, Any] = {"last_price": last, "best_price": best, "worst_price": worst,
                                  "checked_at": _iso(now)}
        if status != "open":
            # Compare with the S&P over the same days: its close on the exit day.
            spy_exit = spy_last
            if exit_day is not None and spy is not None and exit_day in spy.index:
                spy_exit = float(spy.loc[exit_day, "Close"])
            fields.update(status=status, close_price=round(close_price, 4), closed_at=_iso(now),
                          spy_close=spy_exit)
        cols = ", ".join(f"{k} = ?" for k in fields)
        db.execute(f"UPDATE ideas SET {cols} WHERE id = ?", (*fields.values(), r["id"]))
        if r["kind"] == "follow":
            if status != "open":
                fresh = {**r, **fields}
                _alert(fresh, status, (close_price / r["entry"] - 1) * 100)
            elif (not r["half_notified"] and r["target"]
                  and last >= r["entry"] + (r["target"] - r["entry"]) / 2):
                db.execute("UPDATE ideas SET half_notified = 1 WHERE id = ?", (r["id"],))
                _alert({**r, **fields}, "half", (last / r["entry"] - 1) * 100)
        changed += status != "open"
    return changed
