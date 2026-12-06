-- "I forgot my password / first time in Cecil 2.0": requests the owner answers with a link.
CREATE TABLE access_requests (
    id         INTEGER PRIMARY KEY,
    user_id    INTEGER REFERENCES users(id) ON DELETE CASCADE,
    email      TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    handled_at TEXT
);
CREATE INDEX idx_access_requests_open ON access_requests(handled_at)
