"""Owner analytics: exactly where the money (and time) goes.

Source of truth is the `turns` table (one row per chat turn) and `usage` (one row per
model call, linked by turn_id). Calls from before turn logging existed are attached to
inferred turns by `backfill_turns()`.

Three levels: dashboard (everyone) -> user -> conversation (turn by turn, call by call).
"""

from __future__ import annotations

import calendar
import json
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from statistics import median
from typing import Any

from cecil import db
from cecil.llm.pricing import PRICES, WEB_SEARCH_USD

PARTS = ("output", "cache_write", "cache_read", "input", "search", "other")


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _ts(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def parts(u: dict[str, Any]) -> dict[str, float]:
    """Cost of one usage row split by component, plus cache savings and thinking share."""
    p = PRICES.get(u["model"])
    if p is None:  # non-token services (speech-to-text)
        return {"output": 0, "cache_write": 0, "cache_read": 0, "input": 0, "search": 0,
                "other": u["cost_usd"] or 0, "cache_savings": 0, "thinking": 0}
    m = 1_000_000
    out = u["output_tokens"] * p.output / m
    th, tx = u.get("thinking_chars") or 0, u.get("text_chars") or 0
    return {
        "output": out,
        "cache_write": u["cache_write_tokens"] * p.cache_write / m,
        "cache_read": u["cache_read_tokens"] * p.cache_read / m,
        "input": u["input_tokens"] * p.input / m,
        "search": (u["web_searches"] or 0) * WEB_SEARCH_USD,
        "other": 0.0,
        # cache reads at full input price, minus what they cost, minus the write premium
        "cache_savings": (u["cache_read_tokens"] * (p.input - p.cache_read)
                          - u["cache_write_tokens"] * (p.cache_write - p.input)) / m,
        # share of output spent on hidden reasoning (estimated from characters)
        "thinking": out * th / (th + tx) if (th + tx) else 0.0,
    }


def _sum_parts(rows: list[dict[str, Any]]) -> dict[str, float]:
    acc: dict[str, float] = defaultdict(float)
    for u in rows:
        for k, v in parts(u).items():
            acc[k] += v
    return {k: round(v, 5) for k, v in acc.items()}


# ── Backfill: attach old usage rows (before turn logging) to inferred turns ──


def backfill_turns() -> int:
    """Create turns for answers recorded before the turns table existed. Idempotent."""
    created = 0
    convs = db.query("SELECT DISTINCT conversation_id AS id FROM usage WHERE turn_id IS NULL "
                     "AND conversation_id IS NOT NULL")
    for c in convs:
        cid = c["id"]
        conv = db.query_one("SELECT user_id, created_at FROM conversations WHERE id = ?", (cid,))
        if not conv:
            continue
        msgs = db.query("SELECT id, role, api_content, display, model, created_at FROM messages "
                        "WHERE conversation_id = ? ORDER BY id", (cid,))
        start = _ts(conv["created_at"]) - timedelta(minutes=2)
        q_at, q_len, tools = None, 0, []
        for m in msgs:
            disp = json.loads(m["display"] or "{}")
            if m["role"] == "user" and disp.get("text") is not None:
                q_at, q_len, tools = _ts(m["created_at"]), len(disp["text"]), []
                continue
            if m["role"] == "assistant":
                try:
                    tools += [b.get("name", "?") for b in json.loads(m["api_content"])
                              if b.get("type") in ("tool_use", "server_tool_use")]
                except (ValueError, AttributeError):
                    pass
            if m["role"] != "assistant" or not disp or disp.get("route") == "v1":
                continue
            if db.query_one("SELECT id FROM turns WHERE message_id = ?", (m["id"],)):
                start = _ts(m["created_at"]) + timedelta(seconds=2)
                continue
            end = _ts(m["created_at"]) + timedelta(seconds=2)
            began = q_at or start
            tid = db.execute(
                "INSERT INTO turns (user_id, conversation_id, message_id, status, route, model, "
                "rounds, tools, question_chars, answer_chars, ms, started_at, finished_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (conv["user_id"], cid, m["id"], "error" if not disp.get("text") else "ok",
                 disp.get("route"), disp.get("model") or m["model"], 0, json.dumps(tools), q_len,
                 len(disp.get("text", "")), int((_ts(m["created_at"]) - began).total_seconds() * 1000),
                 _iso(began), m["created_at"]))
            db.execute("UPDATE usage SET turn_id = ? WHERE turn_id IS NULL AND conversation_id = ? "
                       "AND created_at > ? AND created_at <= ?", (tid, cid, _iso(start), _iso(end)))
            if q_at:  # first turn's judge call ran before the conversation existed
                db.execute("UPDATE usage SET turn_id = ? WHERE turn_id IS NULL AND user_id = ? AND "
                           "conversation_id IS NULL AND purpose = 'judge' AND created_at > ? AND "
                           "created_at <= ?", (tid, conv["user_id"],
                                               _iso(q_at - timedelta(seconds=60)), _iso(q_at)))
            n = db.query_one("SELECT COUNT(*) n, COALESCE(SUM(cost_usd),0) c FROM usage WHERE "
                             "turn_id = ? AND purpose != 'judge'", (tid,))
            db.execute("UPDATE turns SET rounds = ?, cost_usd = (SELECT COALESCE(SUM(cost_usd),0) "
                       "FROM usage WHERE turn_id = ?) WHERE id = ?", (n["n"], tid, tid))  # type: ignore[index]
            created += 1
            start = end
    return created


# ── Dashboard ────────────────────────────────────────────────────────


def _insights(d: dict[str, Any], lang: str) -> list[str]:
    es = lang == "es"
    out: list[str] = []
    total = d["totals"]["cost_usd"] or 0
    if not total:
        return out
    cp = d["cost_parts"]
    o = cp.get("output", 0) / total * 100
    if o > 45:
        th = cp.get("thinking", 0) / total * 100
        out.append(
            f"El output es {o:.0f}% del gasto ({th:.0f}% es razonamiento interno). Respuestas más "
            f"cortas o menos esfuerzo en rutas rápidas bajarían el costo." if es else
            f"Output is {o:.0f}% of spend ({th:.0f}% is hidden reasoning). Shorter answers or "
            f"lower effort on quick routes would cut cost.")
    w = cp.get("cache_write", 0) / total * 100
    if w > 30:
        out.append(
            f"Escribir caché es {w:.0f}% del gasto: muchas conversaciones son de 1-2 preguntas, "
            f"así que el caché casi no se reutiliza." if es else
            f"Cache writes are {w:.0f}% of spend: many conversations are 1-2 questions long, so "
            f"the cache is rarely reused.")
    routes = sorted(d["by_route"], key=lambda r: -r["cost_usd"])
    if routes:
        r = routes[0]
        out.append(
            f"La ruta '{r['route']}' concentra {r['cost_usd'] / total * 100:.0f}% del gasto "
            f"({r['turns']} respuestas, ${r['avg_cost_usd']:.3f} c/u en promedio)." if es else
            f"The '{r['route']}' route is {r['cost_usd'] / total * 100:.0f}% of spend "
            f"({r['turns']} answers, ${r['avg_cost_usd']:.3f} each on average).")
    users = d["by_user"]
    if users and len(users) > 1 and users[0]["cost_usd"] / total > 0.5:
        u = users[0]
        out.append(
            f"{u['who']} genera {u['cost_usd'] / total * 100:.0f}% del gasto." if es else
            f"{u['who']} drives {u['cost_usd'] / total * 100:.0f}% of spend.")
    srch = cp.get("search", 0) / total * 100
    if srch > 15:
        out.append(f"Las búsquedas web son {srch:.0f}% del gasto." if es else
                   f"Web searches are {srch:.0f}% of spend.")
    st = d["status"]
    bad = st.get("error", 0) + st.get("refusal", 0)
    if bad:
        out.append(f"{bad} respuestas fallaron en este periodo; revisa la conversación." if es else
                   f"{bad} answers failed in this period; check those conversations.")
    if d["totals"]["cache_savings_usd"] > 0:
        s = d["totals"]["cache_savings_usd"]
        out.append(f"El caché ahorró ${s:.2f} ({s / (total + s) * 100:.0f}%)." if es else
                   f"Prompt caching saved ${s:.2f} ({s / (total + s) * 100:.0f}%).")
    return out


def dashboard(days: int = 30, lang: str = "en") -> dict[str, Any]:
    days = max(1, min(int(days), 365))
    now = datetime.now(UTC)
    since = _iso(now - timedelta(days=days))
    usage = db.query("SELECT * FROM usage WHERE created_at >= ?", (since,))
    turns = db.query("SELECT t.*, u.display_name AS who FROM turns t LEFT JOIN users u ON "
                     "u.id = t.user_id WHERE t.started_at >= ?", (since,))
    users = {u["id"]: u for u in db.query("SELECT id, display_name, role, monthly_cap_usd FROM users")}

    cost = sum(u["cost_usd"] or 0 for u in usage)
    cp = _sum_parts(usage)
    answers = [t for t in turns if t["status"] == "ok"]
    secs = sorted((t["ms"] or 0) / 1000 for t in answers if t["ms"])

    # month-to-date projection
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    mtd = db.query_one("SELECT COALESCE(SUM(cost_usd),0) c FROM usage WHERE created_at >= ?",
                       (_iso(month_start),))["c"]  # type: ignore[index]
    dim = calendar.monthrange(now.year, now.month)[1]
    elapsed = max((now - month_start).total_seconds() / 86400, 0.5)

    by_purpose: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    by_model: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for u in usage:
        for bucket, key in ((by_purpose, u["purpose"]), (by_model, u["model"])):
            bucket[key]["calls"] += 1
            bucket[key]["cost_usd"] += u["cost_usd"] or 0
            bucket[key]["output_tokens"] += u["output_tokens"]

    by_route: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for t in turns:
        r = by_route[t["route"] or t["status"]]
        r["turns"] += 1
        r["cost_usd"] += t["cost_usd"] or 0
        r["ms"] += t["ms"] or 0
        r["rounds"] += t["rounds"] or 0

    user_cost: dict[int | None, float] = defaultdict(float)
    for u in usage:
        user_cost[u["user_id"]] += u["cost_usd"] or 0
    user_turns: dict[int | None, list[dict[str, Any]]] = defaultdict(list)
    for t in turns:
        user_turns[t["user_id"]].append(t)
    by_user = []
    for uid in set(user_cost) | set(user_turns):
        ts = user_turns.get(uid, [])
        ok = [t for t in ts if t["status"] == "ok"]
        info = users.get(uid) or {}
        routes = Counter(t["route"] for t in ts if t["route"])
        by_user.append({
            "user_id": uid, "who": info.get("display_name") or "system", "role": info.get("role"),
            "cost_usd": round(user_cost.get(uid, 0), 4), "answers": len(ok), "turns": len(ts),
            "avg_cost_usd": round(user_cost.get(uid, 0) / len(ok), 4) if ok else 0,
            "top_route": routes.most_common(1)[0][0] if routes else None,
            "last_active": max((t["started_at"] for t in ts), default=None),
            "share_pct": round(user_cost.get(uid, 0) / cost * 100, 1) if cost else 0,
        })
    by_user.sort(key=lambda r: -r["cost_usd"])

    daily: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for u in usage:
        name = (users.get(u["user_id"]) or {}).get("display_name") or "system"
        daily[u["created_at"][:10]][name] += u["cost_usd"] or 0
    day_list = []
    for i in range(days - 1, -1, -1):
        dkey = (now - timedelta(days=i)).strftime("%Y-%m-%d")
        day_list.append({"date": dkey, "by_user": {k: round(v, 4) for k, v in daily[dkey].items()},
                         "cost_usd": round(sum(daily[dkey].values()), 4),
                         "answers": sum(1 for t in answers if t["started_at"][:10] == dkey)})

    tool_count: Counter[str] = Counter()
    tool_turns: dict[str, list[float]] = defaultdict(list)
    for t in turns:
        names = json.loads(t["tools"] or "[]")
        tool_count.update(names)
        for n in set(names):
            tool_turns[n].append(t["cost_usd"] or 0)
    chat_calls = [u for u in usage if u["purpose"] in ("chat", "deep_dive")]
    ctx = [u["input_tokens"] + u["cache_write_tokens"] + u["cache_read_tokens"] for u in chat_calls]

    d = {
        "days": days,
        "totals": {
            "cost_usd": round(cost, 4),
            "answers": len(answers),
            "turns": len(turns),
            "calls": len(usage),
            "avg_cost_per_answer_usd": round(sum(t["cost_usd"] or 0 for t in answers) / len(answers), 4)
            if answers else 0,
            "median_seconds": round(median(secs), 1) if secs else None,
            "p90_seconds": round(secs[max(0, int(len(secs) * 0.9) - 1)], 1) if secs else None,
            "cache_savings_usd": round(cp.get("cache_savings", 0), 4),
            "month_to_date_usd": round(mtd, 4),
            "projected_month_usd": round(mtd / elapsed * dim, 2),
            "tokens": {k: sum(u[k] for u in usage) for k in (
                "input_tokens", "output_tokens", "cache_write_tokens", "cache_read_tokens")},
            "avg_context_tokens": round(sum(ctx) / len(ctx)) if ctx else 0,
            "max_context_tokens": max(ctx) if ctx else 0,
        },
        "cost_parts": {k: cp.get(k, 0) for k in (*PARTS, "thinking")},
        "status": dict(Counter(t["status"] for t in turns)),
        "by_purpose": sorted(({"purpose": k, **{kk: round(vv, 4) for kk, vv in v.items()}}
                              for k, v in by_purpose.items()), key=lambda r: -r["cost_usd"]),
        "by_model": sorted(({"model": k, **{kk: round(vv, 4) for kk, vv in v.items()}}
                            for k, v in by_model.items()), key=lambda r: -r["cost_usd"]),
        "by_route": sorted(({"route": k, "turns": int(v["turns"]),
                             "cost_usd": round(v["cost_usd"], 4),
                             "avg_cost_usd": round(v["cost_usd"] / v["turns"], 4),
                             "avg_seconds": round(v["ms"] / v["turns"] / 1000, 1),
                             "avg_rounds": round(v["rounds"] / v["turns"], 1)}
                            for k, v in by_route.items()), key=lambda r: -r["cost_usd"]),
        "by_user": by_user,
        "daily": day_list,
        "tools": [{"tool": k, "calls": n, "turns": len(tool_turns[k]),
                   "avg_turn_cost_usd": round(sum(tool_turns[k]) / len(tool_turns[k]), 4)}
                  for k, n in tool_count.most_common()],
        "costliest": [{k: t[k] for k in ("id", "conversation_id", "message_id", "who", "route",
                                         "model", "status", "rounds", "ms", "cost_usd",
                                         "started_at")}
                      for t in sorted(turns, key=lambda t: -(t["cost_usd"] or 0))[:10]],
    }
    d["insights"] = _insights(d, lang)
    return d


# ── Drill-downs ──────────────────────────────────────────────────────


def user_detail(user_id: int, days: int = 30) -> dict[str, Any]:
    since = _iso(datetime.now(UTC) - timedelta(days=max(1, min(int(days), 365))))
    u = db.query_one("SELECT id, display_name, email, role, monthly_cap_usd, created_at FROM users "
                     "WHERE id = ?", (user_id,))
    convs = db.query(
        """SELECT c.id, c.title, c.updated_at,
                  COUNT(t.id) AS turns,
                  SUM(CASE WHEN t.status = 'ok' THEN 1 ELSE 0 END) AS answers,
                  COALESCE(SUM(t.cost_usd), 0) AS cost_usd,
                  COALESCE(AVG(t.ms), 0) AS avg_ms
           FROM conversations c JOIN turns t ON t.conversation_id = c.id
           WHERE c.user_id = ? AND t.started_at >= ?
           GROUP BY c.id ORDER BY cost_usd DESC""", (user_id, since))
    usage = db.query("SELECT * FROM usage WHERE user_id = ? AND created_at >= ?", (user_id, since))
    return {"user": u, "conversations": convs, "cost_parts": _sum_parts(usage),
            "cost_usd": round(sum(x["cost_usd"] or 0 for x in usage), 4)}


PLAN_FIELDS = ("ticker", "action", "entry", "target", "stop", "horizon_days", "win_pct", "conviction",
               "status", "return_pct")


def _answer(message_id: int | None) -> dict[str, Any]:
    """What Cecil showed for a turn (owner-only view: Carlos reads full answers to audit quality)."""
    if message_id is None:
        return {}
    row = db.query_one("SELECT display FROM messages WHERE id = ? AND role = 'assistant'", (message_id,))
    try:
        return json.loads(row["display"]) if row and row["display"] else {}
    except ValueError:
        return {}


def conversation_detail(conversation_id: int) -> dict[str, Any]:
    conv = db.query_one("SELECT c.id, c.title, c.user_id, u.display_name AS who FROM conversations c "
                        "JOIN users u ON u.id = c.user_id WHERE c.id = ?", (conversation_id,))
    turns = db.query("SELECT * FROM turns WHERE conversation_id = ? ORDER BY id", (conversation_id,))
    questions = db.query("SELECT id, display FROM messages WHERE conversation_id = ? AND role = 'user' "
                         "AND display != '{}' ORDER BY id", (conversation_id,))
    out = []
    for t in turns:
        q = ""
        for m in questions:
            if t["message_id"] is None or m["id"] < t["message_id"]:
                q = json.loads(m["display"]).get("text", "")
        calls = db.query("SELECT purpose, model, input_tokens, output_tokens, cache_write_tokens, "
                         "cache_read_tokens, web_searches, cost_usd, ms, thinking_chars, text_chars, "
                         "created_at FROM usage WHERE turn_id = ? ORDER BY id", (t["id"],))
        answer = _answer(t["message_id"])
        out.append({**t, "tools": json.loads(t["tools"] or "[]"), "question": q,
                    "answer": answer.get("text", ""),
                    "plans": [{k: p.get(k) for k in PLAN_FIELDS} for p in answer.get("plans", [])],
                    "calls": calls, "cost_parts": _sum_parts(calls)})
    return {"conversation": conv, "turns": out,
            "cost_usd": round(sum(t["cost_usd"] or 0 for t in turns), 5)}
