"""In-app notifications: stored in SQLite (so they're waiting tomorrow) and pushed
live to any open browser tab through per-user asyncio queues."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any

from cecil import db

_subscribers: dict[int, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)
_loop: asyncio.AbstractEventLoop | None = None


def bind_loop(loop: asyncio.AbstractEventLoop) -> None:
    """Remember the server's event loop so jobs running in threads can publish."""
    global _loop
    _loop = loop


def notify(user_id: int, kind: str, title: str, body: str = "", link: str | None = None) -> int:
    nid = db.execute(
        "INSERT INTO notifications (user_id, kind, title, body, link) VALUES (?,?,?,?,?)",
        (user_id, kind, title, body, link),
    )
    item = db.query_one("SELECT * FROM notifications WHERE id = ?", (nid,))
    if item:
        _publish(user_id, item)
        from cecil import push

        push.send_async(user_id, title, body, link)
    return nid


def notify_owners(kind: str, title: str, body: str = "", link: str | None = None) -> None:
    for u in db.query("SELECT id FROM users WHERE role = 'owner' AND disabled = 0"):
        notify(u["id"], kind, title, body, link)


def _publish(user_id: int, item: dict[str, Any]) -> None:
    queues = list(_subscribers.get(user_id, ()))
    if not queues:
        return
    try:
        running = asyncio.get_running_loop()
    except RuntimeError:
        running = None
    for q in queues:
        if running is not None:
            q.put_nowait(item)
        elif _loop is not None:
            _loop.call_soon_threadsafe(q.put_nowait, item)


def subscribe(user_id: int) -> asyncio.Queue[dict[str, Any]]:
    q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=100)
    _subscribers[user_id].add(q)
    return q


def unsubscribe(user_id: int, q: asyncio.Queue[dict[str, Any]]) -> None:
    _subscribers[user_id].discard(q)


def list_for(user_id: int, limit: int = 50, before_id: int | None = None) -> list[dict[str, Any]]:
    if before_id:
        return db.query(
            "SELECT * FROM notifications WHERE user_id = ? AND id < ? ORDER BY id DESC LIMIT ?",
            (user_id, before_id, limit),
        )
    return db.query(
        "SELECT * FROM notifications WHERE user_id = ? ORDER BY id DESC LIMIT ?", (user_id, limit)
    )


def unread_count(user_id: int) -> int:
    row = db.query_one(
        "SELECT COUNT(*) AS n FROM notifications WHERE user_id = ? AND read_at IS NULL", (user_id,)
    )
    return int(row["n"]) if row else 0


def mark_read(user_id: int, ids: list[int] | None = None) -> None:
    if ids:
        marks = ",".join("?" * len(ids))
        db.execute(
            f"UPDATE notifications SET read_at = strftime('%Y-%m-%dT%H:%M:%fZ','now') "
            f"WHERE user_id = ? AND read_at IS NULL AND id IN ({marks})",
            (user_id, *ids),
        )
    else:
        db.execute(
            "UPDATE notifications SET read_at = strftime('%Y-%m-%dT%H:%M:%fZ','now') "
            "WHERE user_id = ? AND read_at IS NULL",
            (user_id,),
        )
