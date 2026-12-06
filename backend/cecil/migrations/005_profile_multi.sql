-- Investor profile answers (multi-select), one row per question. The model-facing
-- text lives in user_facts (category 'profile:<question>') and is rebuilt on save.
CREATE TABLE user_profile (
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    question   TEXT NOT NULL,
    codes      TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    PRIMARY KEY (user_id, question)
);
-- The first questionnaire (single answers) is replaced; nobody had completed it in production.
DELETE FROM user_facts WHERE category LIKE 'profile:%'
