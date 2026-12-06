-- Rows imported from Cecil v1 (Supabase), so the import can run twice safely.
CREATE TABLE v1_imports (
    v1_id       TEXT PRIMARY KEY,
    kind        TEXT NOT NULL CHECK (kind IN ('user', 'conversation')),
    v2_id       INTEGER NOT NULL,
    imported_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);
