-- Price and news alerts: "avísame cuando SNOW llegue a 65" / "avísame si hay noticias de SNOW".
CREATE TABLE alerts (
    id              INTEGER PRIMARY KEY,
    user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind            TEXT NOT NULL CHECK (kind IN ('above', 'below', 'news')),
    ticker          TEXT NOT NULL,
    price           REAL,                 -- the level, for above/below (USD)
    ref_price       REAL,                 -- price when the alert was created
    note            TEXT,                 -- the user's reason, e.g. "comprar barato"
    source          TEXT NOT NULL DEFAULT 'chat',
    conversation_id INTEGER REFERENCES conversations(id) ON DELETE SET NULL,
    status          TEXT NOT NULL DEFAULT 'active'
                    CHECK (status IN ('active', 'triggered', 'cancelled', 'expired')),
    created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    expires_at      TEXT NOT NULL,
    triggered_at    TEXT,
    trigger_price   REAL,
    last_price      REAL,
    checked_at      TEXT,
    seen_news       TEXT NOT NULL DEFAULT '[]',  -- headline keys already announced (news)
    last_news_at    TEXT,
    news_count      INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX idx_alerts_active ON alerts(status, kind);
CREATE INDEX idx_alerts_user ON alerts(user_id, status)
