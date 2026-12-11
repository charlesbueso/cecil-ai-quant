"""Facundo's morning brief: one inbox note per user on market days, before the open.

Built from data Cecil already has (Today snapshot + the user's followed ideas), so it
costs nothing to send. Runs from the background refresher; sends once per day per user
between 07:30 and 10:00 Mexico City time, Monday to Friday.
"""

from __future__ import annotations

import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from cecil import db, notifications, today

log = logging.getLogger(__name__)
MX = ZoneInfo("America/Mexico_City")


def _pulse(sym: str) -> dict | None:
    snap = today.snapshot("es")
    return next((p for p in snap["pulse"] if p["symbol"] == sym), None)


def compose(user: dict, now: datetime) -> tuple[str, str]:
    es = (user.get("lang") or "es") == "es"
    name = (user.get("display_name") or "").split(" ")[0]
    snap = today.snapshot("es" if es else "en")
    spx, fx = _pulse("^GSPC"), _pulse("MXN=X")
    parts: list[str] = []
    if spx:
        parts.append(f"S&P 500 {spx['change_pct']:+.1f}% en la última sesión" if es
                      else f"S&P 500 {spx['change_pct']:+.1f}% last session")
    if fx:
        parts.append(f"dólar en ${fx['last']:.2f}" if es else f"USD/MXN {fx['last']:.2f}")
    open_ideas = db.query("SELECT ticker, entry, last_price FROM ideas WHERE kind = 'follow' AND "
                          "user_id = ? AND status = 'open'", (user["id"],))
    if open_ideas:
        best = max(open_ideas, key=lambda r: (r["last_price"] or r["entry"]) / r["entry"])
        ret = ((best["last_price"] or best["entry"]) / best["entry"] - 1) * 100
        parts.append(f"tus {len(open_ideas)} ideas abiertas: la mejor es {best['ticker']} ({ret:+.1f}%)"
                      if es else f"your {len(open_ideas)} open ideas: best is {best['ticker']} ({ret:+.1f}%)")
    featured = snap.get("setups") or {}
    setups = featured.get("items") or []
    if setups:
        from cecil.strategies import NAMES

        names = ", ".join(s["ticker"] for s in setups[:3])
        how = NAMES.get(featured.get("strategy") or "", ("", ""))[0 if es else 1]
        parts.append((f"ideas del día ({how}): {names}" if how else f"ideas del día: {names}") if es
                     else (f"today's ideas ({how}): {names}" if how else f"today's ideas: {names}"))
    if not open_ideas:
        parts.append("sigue una idea y te aviso cuando se mueva" if es
                     else "follow an idea and I'll tell you when it moves")
    title = (f"☀️ Buenos días, {name}: así arranca el mercado" if es
             else f"☀️ Good morning, {name}: here's the market")
    body = " · ".join(parts)
    body = (body[:1].upper() + body[1:] + ".") if body else ""
    return title, body


def maybe_send(now: datetime | None = None) -> int:
    now = (now or datetime.now(MX)).astimezone(MX)
    if now.weekday() >= 5 or not (7 * 60 + 30 <= now.hour * 60 + now.minute < 10 * 60):
        return 0
    snap = today.snapshot("es")
    if not snap.get("ready"):
        return 0
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(ZoneInfo("UTC"))
    day_iso = day_start.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    sent = 0
    day = now.strftime("%Y-%m-%d")
    for user in db.query("SELECT * FROM users WHERE disabled = 0 AND onboarded_at IS NOT NULL"):
        if db.query_one("SELECT 1 FROM notifications WHERE user_id = ? AND kind = 'brief' AND "
                        "(created_at >= ? OR link = ?)", (user["id"], day_iso, f"/chat/?brief={day}")):
            continue
        try:
            title, body = compose(user, now)
            notifications.notify(user["id"], "brief", title, body, f"/chat/?brief={day}")
            sent += 1
        except Exception:
            log.exception("brief for user %s failed", user["id"])
    return sent
