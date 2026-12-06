"""The investor profile asked during onboarding (multi-select where it makes sense).

Answers are stored as codes in user_profile, and as one confirmed user_fact per question
(category "profile:<question>") written in plain English for Claude, so every answer
is personalized from the first question.
"""

from __future__ import annotations

import json
from typing import Any

from cecil import db

# question -> (multi, model-facing prefix, {code: model-facing label}); codes match the web copy.
QUESTIONS: dict[str, tuple[bool, str, dict[str, str]]] = {
    "experience": (False, "Investor level", {
        "starting": "just starting",
        "intermediate": "intermediate",
        "advanced": "advanced",
        "pro": "professional / full-time trader",
    }),
    "style": (True, "Investing style", {
        "buy_hold": "long-term buy & hold",
        "swing": "swing trading (days to weeks)",
        "day": "day trading",
        "dividends": "dividends / income",
        "value": "value investing",
        "growth": "growth / momentum",
        "options": "options",
        "index": "index funds / ETFs",
    }),
    "markets": (True, "Markets traded", {
        "us": "US stocks (in Mexico via SIC)",
        "bmv": "Mexican stocks (BMV)",
        "etfs": "ETFs",
        "crypto": "crypto",
        "fibras": "FIBRAs (Mexican REITs)",
        "cetes": "CETES / bonds",
        "derivatives": "options / futures",
    }),
    "horizon": (True, "Holding periods", {
        "days": "days to weeks",
        "months": "months",
        "years": "1-5 years",
        "decades": "5+ years (wealth / retirement)",
    }),
    "risk": (True, "Risk management", {
        "stop_always": "always uses stop-losses",
        "stop_mental": "uses mental stops",
        "average_down": "averages down",
        "fixed_size": "fixed % position sizing",
        "hedge": "hedges with options",
        "hold": "rides out volatility",
    }),
    "drawdown": (False, "Max drawdown tolerated on a position before exiting", {
        "5": "up to 5%",
        "15": "5-15%",
        "30": "15-30%",
        "more": "over 30% if the thesis holds",
    }),
    "portfolio": (False, "Portfolio size", {
        "lt50k": "under 50,000 MXN",
        "50k_500k": "50,000-500,000 MXN",
        "500k_5m": "500,000-5,000,000 MXN",
        "gt5m": "over 5,000,000 MXN",
        "skip": "",
    }),
    "monthly": (False, "Monthly contributions", {
        "none": "no fixed monthly contribution",
        "lt5k": "under 5,000 MXN a month",
        "5k_20k": "5,000-20,000 MXN a month",
        "20k_100k": "20,000-100,000 MXN a month",
        "gt100k": "over 100,000 MXN a month",
        "skip": "",
    }),
    "broker": (True, "Brokers / platforms", {
        "gbm": "GBM+",
        "mx_other": "another Mexican broker (Kuspit, Bursanet...)",
        "ibkr": "Interactive Brokers",
        "us_other": "a US broker (Fidelity, Schwab...)",
        "crypto_ex": "a crypto exchange (Bitso, Binance...)",
        "cetes_directo": "CETES Directo",
    }),
}


def _codes(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value] if value else []
    if isinstance(value, list):
        return [str(v) for v in value if v]
    return []


def get(user_id: int) -> dict[str, list[str]]:
    rows = db.query("SELECT question, codes FROM user_profile WHERE user_id = ?", (user_id,))
    return {r["question"]: json.loads(r["codes"]) for r in rows}


def save(user_id: int, answers: dict[str, Any]) -> dict[str, list[str]]:
    with db.transaction():
        for q, (multi, prefix, options) in QUESTIONS.items():
            if q not in answers:
                continue
            codes = [c for c in _codes(answers[q]) if c in options]
            if not multi:
                codes = codes[:1]
            db.execute(
                "INSERT INTO user_profile (user_id, question, codes) VALUES (?,?,?) "
                "ON CONFLICT(user_id, question) DO UPDATE SET codes = excluded.codes, "
                "updated_at = strftime('%Y-%m-%dT%H:%M:%fZ','now')",
                (user_id, q, json.dumps(codes)))
            db.execute("DELETE FROM user_facts WHERE user_id = ? AND category = ?",
                       (user_id, f"profile:{q}"))
            labels = [options[c] for c in codes if options[c]]
            if labels:
                db.execute(
                    "INSERT INTO user_facts (user_id, category, fact, source, status, confirmed_at) "
                    "VALUES (?,?,?,?, 'confirmed', strftime('%Y-%m-%dT%H:%M:%fZ','now'))",
                    (user_id, f"profile:{q}", f"{prefix}: {'; '.join(labels)}.", "onboarding"))
    return get(user_id)
