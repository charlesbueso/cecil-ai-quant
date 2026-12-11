-- Honest odds: ideas.win_pct now holds the estimated odds (raw history shrunk toward the
-- average stock, see tools/odds.py). odds_raw keeps the raw 2y/6m history rate for audit.
ALTER TABLE ideas ADD COLUMN odds_raw REAL;
UPDATE ideas SET odds_raw = win_pct WHERE win_pct IS NOT NULL;
