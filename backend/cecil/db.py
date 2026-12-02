"""SQLite access: one shared connection (WAL), a lock, and a tiny migration runner.

Cecil runs as a single process on a 512 MB Pi Zero 2W, so a single
connection guarded by a lock is simpler and lighter than a pool.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from importlib import resources
from pathlib import Path
from typing import Any

_lock = threading.RLock()
_conn: sqlite3.Connection | None = None
_conn_path: Path | None = None


def connect(path: Path) -> sqlite3.Connection:
    """Open (or reuse) the process-wide connection and apply migrations."""
    global _conn, _conn_path
    with _lock:
        if _conn is not None and _conn_path == path:
            return _conn
        if _conn is not None:
            _conn.close()
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA busy_timeout=5000")
        _migrate(conn)
        _conn, _conn_path = conn, path
        return conn


def get_conn() -> sqlite3.Connection:
    if _conn is None:
        from cecil.config import get_settings

        return connect(get_settings().db_path)
    return _conn


def close() -> None:
    global _conn, _conn_path
    with _lock:
        if _conn is not None:
            _conn.close()
        _conn, _conn_path = None, None


def _migrate(conn: sqlite3.Connection) -> None:
    conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name TEXT PRIMARY KEY)")
    done = {r[0] for r in conn.execute("SELECT name FROM schema_migrations")}
    files = sorted(
        (f for f in resources.files("cecil.migrations").iterdir() if f.name.endswith(".sql")),
        key=lambda f: f.name,
    )
    for f in files:
        if f.name in done:
            continue
        sql = f.read_text(encoding="utf-8")
        conn.execute("BEGIN")
        try:
            for stmt in _split_sql(sql):
                conn.execute(stmt)
            conn.execute("INSERT INTO schema_migrations (name) VALUES (?)", (f.name,))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise


def _split_sql(sql: str) -> Iterable[str]:
    """Split a migration file into statements (no semicolons inside our SQL strings)."""
    lines = [ln for ln in sql.splitlines() if not ln.strip().startswith("--")]
    for stmt in "\n".join(lines).split(";"):
        if stmt.strip():
            yield stmt


# ── Query helpers ────────────────────────────────────────────────────


def query(sql: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
    with _lock:
        return [dict(r) for r in get_conn().execute(sql, tuple(params)).fetchall()]


def query_one(sql: str, params: Iterable[Any] = ()) -> dict[str, Any] | None:
    with _lock:
        row = get_conn().execute(sql, tuple(params)).fetchone()
        return dict(row) if row else None


def execute(sql: str, params: Iterable[Any] = ()) -> int:
    """Run a write; returns lastrowid."""
    with _lock:
        cur = get_conn().execute(sql, tuple(params))
        return int(cur.lastrowid or 0)


@contextmanager
def transaction() -> Iterator[sqlite3.Connection]:
    with _lock:
        conn = get_conn()
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise


def dumps(obj: Any) -> str:
    """Deterministic JSON (stable key order) - replayed history must be byte-identical."""
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=False)


def backup_to(dest: Path) -> None:
    """Consistent online snapshot (used by the nightly backup job)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    with _lock:
        target = sqlite3.connect(dest)
        try:
            get_conn().backup(target)
        finally:
            target.close()
