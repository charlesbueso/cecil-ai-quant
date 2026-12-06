"""Import users and conversations from Cecil v1 (Supabase) into the SQLite database.

Input is the JSON written by scripts/export_v1_supabase.py:
  {"users": [...], "conversations": [...], "messages": [...]}

Safe to run twice: every imported v1 id is recorded in v1_imports.
- A v1 user whose email already exists in v2 (e.g. the owner) is linked, not duplicated.
- New users keep their v1 bcrypt hash when the export has it (same password as before);
  otherwise they get an unusable password and the owner sends them a reset link.
- History is normalized so roles alternate (Claude replays it on later turns).
"""

from __future__ import annotations

import json
import re
import secrets
from pathlib import Path
from typing import Any

from cecil import db, notifications
from cecil.engine.prompts import SYSTEM_PROMPT

_ES = re.compile(r"[¿¡ñáéíóú]|\b(que|qué|cómo|como|para|una|del|las|los|acciones|invertir|"
                 r"cuánto|dónde|porque|también)\b", re.I)
_EN = re.compile(r"\b(the|what|how|should|stock|stocks|invest|which|would|could|is|are)\b", re.I)

PLACEHOLDER_ANSWER = "(No answer was saved for this message in Cecil v1.)"
PLACEHOLDER_QUESTION = "(Conversation continued from Cecil v1.)"


def _iso(ts: str | None) -> str | None:
    """Supabase timestamptz -> the ISO format v2 stores ('...Z')."""
    if not ts:
        return None
    ts = ts.replace("+00:00", "Z")
    return ts if ts.endswith("Z") else ts + "Z"


def _guess_lang(texts: list[str]) -> str:
    joined = " ".join(texts)[:20000]
    return "es" if len(_ES.findall(joined)) > len(_EN.findall(joined)) else "en"


def _mapped(v1_id: str) -> int | None:
    row = db.query_one("SELECT v2_id FROM v1_imports WHERE v1_id = ?", (v1_id,))
    return row["v2_id"] if row else None


def _steps(raw: Any) -> list[dict[str, Any]]:
    out = []
    for i, st in enumerate(raw or []):
        if not isinstance(st, dict):
            continue
        agent = str(st.get("agent") or "agent").replace("_", " ").strip().capitalize()
        ok = str(st.get("status") or "done").lower() not in ("error", "failed")
        out.append({"id": f"v1-{i}", "label": f"{agent} (Cecil v1)",
                    "status": "done" if ok else "error"})
    return out[:12]


def run(path: Path) -> dict[str, int]:
    data = json.loads(path.read_text(encoding="utf-8"))
    users = data.get("users", [])
    convs = data.get("conversations", [])
    msgs = data.get("messages", [])
    stats = {"users_created": 0, "users_linked": 0, "conversations": 0, "messages": 0}

    by_conv: dict[str, list[dict[str, Any]]] = {}
    for m in sorted(msgs, key=lambda m: m.get("created_at") or ""):
        by_conv.setdefault(m["conversation_id"], []).append(m)
    user_texts: dict[str, list[str]] = {}
    for c in convs:
        user_texts.setdefault(c["user_id"], []).extend(
            m.get("content") or "" for m in by_conv.get(c["id"], []) if m["role"] == "user")

    # ── Users ──
    user_map: dict[str, int] = {}
    new_users: list[tuple[int, str]] = []
    for u in users:
        email = (u.get("email") or "").strip().lower()
        if not email:
            continue
        existing = _mapped(u["id"])
        if existing:
            user_map[u["id"]] = existing
            # A later export may carry the v1 password: give it to accounts that never had one.
            row = db.query_one("SELECT password_hash FROM users WHERE id = ?", (existing,))
            if u.get("password_hash") and row and row["password_hash"].startswith("!"):
                db.execute("UPDATE users SET password_hash = ? WHERE id = ?",
                           (u["password_hash"], existing))
                stats["passwords_restored"] = stats.get("passwords_restored", 0) + 1
            continue
        row = db.query_one("SELECT id FROM users WHERE email = ?", (email,))
        if row:
            uid = row["id"]
            stats["users_linked"] += 1
        else:
            pw = u.get("password_hash") or ("!" + secrets.token_urlsafe(24))  # "!" = unusable
            lang = _guess_lang(user_texts.get(u["id"], []))
            uid = db.execute(
                "INSERT INTO users (email, password_hash, display_name, role, lang, created_at) "
                "VALUES (?,?,?,?,?,COALESCE(?, strftime('%Y-%m-%dT%H:%M:%fZ','now')))",
                (email, pw, (u.get("display_name") or email.split("@")[0])[:80], "friend", lang,
                 _iso(u.get("created_at"))),
            )
            new_users.append((uid, lang))
            stats["users_created"] += 1
        db.execute("INSERT INTO v1_imports (v1_id, kind, v2_id) VALUES (?,?,?)",
                   (u["id"], "user", uid))
        user_map[u["id"]] = uid

    # ── Conversations + messages ──
    for c in sorted(convs, key=lambda c: c.get("created_at") or ""):
        if _mapped(c["id"]) or c["user_id"] not in user_map:
            continue
        rows = [m for m in by_conv.get(c["id"], []) if m["role"] in ("user", "assistant")]
        if not rows:
            continue
        uid = user_map[c["user_id"]]
        lang = _guess_lang([m.get("content") or "" for m in rows if m["role"] == "user"])
        created = _iso(c.get("created_at"))
        updated = _iso(c.get("updated_at")) or _iso(rows[-1].get("created_at")) or created

        # Normalize to strict user/assistant alternation for replay.
        seq: list[dict[str, Any]] = []
        for m in rows:
            text = (m.get("content") or "").strip() or "(empty)"
            meta = m.get("metadata") or {}
            if meta.get("attachments"):
                text += "\n\n[An attachment from Cecil v1 was not carried over.]"
            item = {"role": m["role"], "text": text, "at": _iso(m.get("created_at")),
                    "steps": _steps(meta.get("agent_steps")), "hidden": False}
            if not seq and item["role"] == "assistant":
                seq.append({"role": "user", "text": PLACEHOLDER_QUESTION, "at": item["at"],
                            "steps": [], "hidden": True})
            if seq and seq[-1]["role"] == item["role"]:
                if item["role"] == "user":
                    seq.append({"role": "assistant", "text": PLACEHOLDER_ANSWER,
                                "at": item["at"], "steps": [], "hidden": True})
                else:  # two answers in a row: keep both texts in one turn
                    seq[-1]["text"] += "\n\n" + item["text"]
                    seq[-1]["steps"] += item["steps"]
                    continue
            seq.append(item)
        if seq[-1]["role"] == "user":
            seq.append({"role": "assistant", "text": PLACEHOLDER_ANSWER, "at": seq[-1]["at"],
                        "steps": [], "hidden": True})

        with db.transaction():
            cid = db.execute(
                "INSERT INTO conversations (user_id, title, lang, system_prompt, created_at, "
                "updated_at) VALUES (?,?,?,?,COALESCE(?, strftime('%Y-%m-%dT%H:%M:%fZ','now')),"
                "COALESCE(?, strftime('%Y-%m-%dT%H:%M:%fZ','now')))",
                (uid, (c.get("title") or rows[0].get("content") or "Cecil v1")[:80], lang,
                 SYSTEM_PROMPT, created, updated),
            )
            for item in seq:
                if item["hidden"]:
                    display: dict[str, Any] = {}
                elif item["role"] == "user":
                    display = {"text": item["text"], "attachments": []}
                else:
                    display = {"text": item["text"], "steps": item["steps"], "charts": [],
                               "route": "v1"}
                db.execute(
                    "INSERT INTO messages (conversation_id, role, api_content, display, "
                    "created_at) VALUES (?,?,?,?,COALESCE(?, strftime('%Y-%m-%dT%H:%M:%fZ','now')))",
                    (cid, item["role"], db.dumps([{"type": "text", "text": item["text"]}]),
                     db.dumps(display), item["at"] or created),
                )
                stats["messages"] += 1
            db.execute("INSERT INTO v1_imports (v1_id, kind, v2_id) VALUES (?,?,?)",
                       (c["id"], "conversation", cid))
        stats["conversations"] += 1

    for uid, lang in new_users:
        es = lang == "es"
        notifications.notify(
            uid, "system",
            "Bienvenido a Cecil 2.0" if es else "Welcome to Cecil 2.0",
            "Tus conversaciones de la versión anterior ya están aquí." if es
            else "Your conversations from the previous version are here.",
        )
    return stats
