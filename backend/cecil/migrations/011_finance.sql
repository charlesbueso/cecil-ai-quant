-- The owner's private ledger: SAT CFDIs, bank statements, Fidelity history and fixed commitments.
-- Owner-only by design (enforced in the API and the chat tool), never shown to friends.
CREATE TABLE fin_docs (
    id          INTEGER PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    filename    TEXT NOT NULL,
    kind        TEXT NOT NULL DEFAULT 'unknown', -- sat, fidelity, statement, unknown
    sha256      TEXT NOT NULL,
    size        INTEGER NOT NULL,
    stored_as   TEXT NOT NULL,                   -- file name under <data>/finance/
    status      TEXT NOT NULL DEFAULT 'processing'
                CHECK (status IN ('processing', 'done', 'error')),
    entries     INTEGER NOT NULL DEFAULT 0,      -- new ledger rows from this file
    skipped     INTEGER NOT NULL DEFAULT 0,      -- rows already in the ledger (overlapping exports)
    note        TEXT,                            -- what was found, or why it failed
    period      TEXT,                            -- e.g. "2025-01-01 – 2025-12-31"
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    UNIQUE (user_id, sha256)
);

CREATE TABLE fin_entries (
    id           INTEGER PRIMARY KEY,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    doc_id       INTEGER REFERENCES fin_docs(id) ON DELETE CASCADE,
    uid          TEXT NOT NULL,     -- dedupe key: CFDI UUID, or a hash of the row
    source       TEXT NOT NULL,     -- sat, fidelity, bank
    account      TEXT,              -- e.g. "BBVA ····1234", "Fidelity Z123"
    date         TEXT NOT NULL,     -- YYYY-MM-DD
    kind         TEXT NOT NULL,     -- payroll, invoice_issued, invoice_received, buy, sell, deposit…
    amount       REAL NOT NULL,     -- signed from the user's side: + money in, - money out
    currency     TEXT NOT NULL DEFAULT 'MXN',
    counterparty TEXT,
    rfc          TEXT,
    description  TEXT,
    category     TEXT,
    ticker       TEXT,
    quantity     REAL,
    meta         TEXT NOT NULL DEFAULT '{}',
    created_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    UNIQUE (user_id, uid)
);
CREATE INDEX idx_fin_entries_date ON fin_entries(user_id, date);
CREATE INDEX idx_fin_entries_kind ON fin_entries(user_id, kind);

-- Known commitments and facts: "Nelnet $215 USD/month from 2027-01".
CREATE TABLE fin_facts (
    id         INTEGER PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    label      TEXT NOT NULL,
    amount     REAL,
    currency   TEXT NOT NULL DEFAULT 'MXN',
    frequency  TEXT NOT NULL DEFAULT 'monthly' CHECK (frequency IN ('monthly', 'yearly', 'once', 'none')),
    starts_on  TEXT,
    ends_on    TEXT,
    note       TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE fin_settings (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    key     TEXT NOT NULL,
    value   TEXT NOT NULL,
    PRIMARY KEY (user_id, key)
)
