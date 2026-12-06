-- One row per chat turn, so the owner can see exactly where money and time go.
CREATE TABLE turns (
    id              INTEGER PRIMARY KEY,
    user_id         INTEGER REFERENCES users(id) ON DELETE SET NULL,
    conversation_id INTEGER REFERENCES conversations(id) ON DELETE SET NULL,
    message_id      INTEGER,
    status          TEXT NOT NULL DEFAULT 'running',  -- ok, clarify, budget, refusal, error
    route           TEXT,
    wants_picks     INTEGER NOT NULL DEFAULT 0,
    deep_dive       INTEGER NOT NULL DEFAULT 0,
    model           TEXT,
    rounds          INTEGER NOT NULL DEFAULT 0,
    tools           TEXT NOT NULL DEFAULT '[]',
    question_chars  INTEGER NOT NULL DEFAULT 0,
    answer_chars    INTEGER NOT NULL DEFAULT 0,
    attachments     INTEGER NOT NULL DEFAULT 0,
    ms              INTEGER,
    cost_usd        REAL NOT NULL DEFAULT 0,
    started_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    finished_at     TEXT
);
CREATE INDEX idx_turns_user ON turns(user_id, started_at);
CREATE INDEX idx_turns_conv ON turns(conversation_id);
ALTER TABLE usage ADD COLUMN turn_id INTEGER REFERENCES turns(id) ON DELETE SET NULL;
ALTER TABLE usage ADD COLUMN ms INTEGER;
ALTER TABLE usage ADD COLUMN thinking_chars INTEGER;
ALTER TABLE usage ADD COLUMN text_chars INTEGER;
CREATE INDEX idx_usage_turn ON usage(turn_id);
CREATE INDEX idx_usage_created ON usage(created_at)
