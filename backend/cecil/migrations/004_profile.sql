-- Money display currency (pesos by default: Cecil's users are in Mexico) and onboarding state.
ALTER TABLE users ADD COLUMN currency TEXT NOT NULL DEFAULT 'MXN';
ALTER TABLE users ADD COLUMN onboarded_at TEXT
