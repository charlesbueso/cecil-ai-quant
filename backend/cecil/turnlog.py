"""Per-turn bookkeeping: a turns row per chat turn, and the current turn id in a
context variable so every usage row recorded during the turn is linked to it."""

from __future__ import annotations

import json
import time
from contextvars import ContextVar
from typing import Any

from cecil import db

_current: ContextVar[int | None] = ContextVar("cecil_turn", default=None)


def current() -> int | None:
    return _current.get()


class Turn:
    def __init__(self, user_id: int, conversation_id: int | None, question_chars: int,
                 attachments: int, deep_dive: bool):
        self.t0 = time.monotonic()
        self.done = False
        self.id = db.execute(
            "INSERT INTO turns (user_id, conversation_id, question_chars, attachments, deep_dive) "
            "VALUES (?,?,?,?,?)",
            (user_id, conversation_id, question_chars, attachments, int(deep_dive)))
        self._token = _current.set(self.id)

    def update(self, **fields: Any) -> None:
        if "tools" in fields:
            fields["tools"] = json.dumps(fields["tools"])
        cols = ", ".join(f"{k} = ?" for k in fields)
        db.execute(f"UPDATE turns SET {cols} WHERE id = ?", (*fields.values(), self.id))

    def finish(self, status: str, **fields: Any) -> None:
        if self.done:
            return
        self.done = True
        cost = db.query_one("SELECT COALESCE(SUM(cost_usd), 0) AS c FROM usage WHERE turn_id = ?",
                            (self.id,))
        self.update(status=status, ms=int((time.monotonic() - self.t0) * 1000),
                    cost_usd=float(cost["c"]) if cost else 0.0,
                    finished_at=db.query_one(
                        "SELECT strftime('%Y-%m-%dT%H:%M:%fZ','now') AS n")["n"],  # type: ignore[index]
                    **fields)
        try:
            _current.reset(self._token)
        except ValueError:  # finished from a different context (generator closed elsewhere)
            _current.set(None)
