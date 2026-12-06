-- Trade ideas. kind='rec': every plan Cecil recommends (its public track record, shadow
-- picks included). kind='follow': an idea a user chose to follow (gets alerts).
CREATE TABLE ideas (
    id              INTEGER PRIMARY KEY,
    kind            TEXT NOT NULL CHECK (kind IN ('rec', 'follow')),
    user_id         INTEGER REFERENCES users(id) ON DELETE CASCADE,
    rec_id          INTEGER REFERENCES ideas(id) ON DELETE SET NULL,  -- follow -> the rec it came from
    conversation_id INTEGER REFERENCES conversations(id) ON DELETE SET NULL,
    turn_id         INTEGER,
    source          TEXT NOT NULL DEFAULT 'chat',  -- chat, today, manual
    ticker          TEXT NOT NULL,
    action          TEXT NOT NULL DEFAULT 'buy',   -- buy, avoid
    entry           REAL NOT NULL,
    target          REAL,
    stop            REAL,
    horizon_days    INTEGER NOT NULL DEFAULT 10,   -- trading days
    conviction      TEXT,
    thesis          TEXT,
    win_pct         REAL,                          -- historical odds when proposed
    created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    expires_at      TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'open' CHECK (status IN
                        ('open', 'target', 'stop', 'expired', 'closed')),
    closed_at       TEXT,
    close_price     REAL,
    last_price      REAL,
    best_price      REAL,
    worst_price     REAL,
    spy_entry       REAL,                          -- S&P 500 benchmark at entry
    spy_close       REAL,
    half_notified   INTEGER NOT NULL DEFAULT 0,
    checked_at      TEXT
);
CREATE INDEX idx_ideas_open ON ideas(status, kind);
CREATE INDEX idx_ideas_user ON ideas(user_id, kind, status)
