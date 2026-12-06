"""Spend tracking and limits.

- The owner is never blocked (they get a notification past a monthly threshold).
- Each friend has a personal monthly ceiling (default $5, set per person in Admin).
- Opus (deep dive) is owner-only - enforced in the engine too.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from cecil import db
from cecil.config import get_settings
from cecil.llm.pricing import Usage


def month_start_iso(now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    return now.strftime("%Y-%m-01T00:00:00.000000Z")


def record(user_id: int | None, conversation_id: int | None, purpose: str, usage: Usage, *,
           ms: int | None = None, thinking_chars: int | None = None,
           text_chars: int | None = None) -> float:
    """Store one model call. It's linked to the running chat turn (if any) for analytics."""
    from cecil import turnlog

    cost = usage.cost_usd
    db.execute(
        """INSERT INTO usage (user_id, conversation_id, purpose, model, input_tokens,
           output_tokens, cache_write_tokens, cache_read_tokens, web_searches, cost_usd,
           turn_id, ms, thinking_chars, text_chars)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (user_id, conversation_id, purpose, usage.model, usage.input_tokens, usage.output_tokens,
         usage.cache_write_tokens, usage.cache_read_tokens, usage.web_searches, cost,
         turnlog.current(), ms, thinking_chars, text_chars),
    )
    return cost


def record_cost(user_id: int | None, purpose: str, model: str, cost_usd: float) -> float:
    """For non-token services (speech-to-text)."""
    db.execute("INSERT INTO usage (user_id, purpose, model, cost_usd) VALUES (?,?,?,?)",
               (user_id, purpose, model, cost_usd))
    return cost_usd


def spent_this_month(user_id: int) -> float:
    row = db.query_one(
        "SELECT COALESCE(SUM(cost_usd), 0) AS s FROM usage WHERE user_id = ? AND created_at >= ?",
        (user_id, month_start_iso()),
    )
    return float(row["s"]) if row else 0.0


def friends_spent_this_month() -> float:
    """All friends together this month (shown in Admin; not a limit)."""
    row = db.query_one(
        """SELECT COALESCE(SUM(u.cost_usd), 0) AS s FROM usage u JOIN users x ON x.id = u.user_id
           WHERE x.role = 'friend' AND u.created_at >= ?""",
        (month_start_iso(),),
    )
    return float(row["s"]) if row else 0.0


@dataclass
class BudgetCheck:
    allowed: bool
    remaining_usd: float | None  # None = unlimited (owner)
    reason: str = ""  # "personal" when blocked


def check(user: dict, estimated_usd: float) -> BudgetCheck:
    if user["role"] == "owner":
        return BudgetCheck(True, None)
    s = get_settings()
    personal_cap = user.get("monthly_cap_usd") or s.friend_default_monthly_usd
    personal_left = personal_cap - spent_this_month(user["id"])
    if personal_left < estimated_usd:
        return BudgetCheck(False, max(personal_left, 0.0), "personal")
    return BudgetCheck(True, personal_left)


def summary(user: dict) -> dict:
    s = get_settings()
    spent = spent_this_month(user["id"])
    if user["role"] == "owner":
        return {"spent_usd": round(spent, 4), "cap_usd": None}
    cap = user.get("monthly_cap_usd") or s.friend_default_monthly_usd
    return {"spent_usd": round(spent, 4), "cap_usd": cap}
