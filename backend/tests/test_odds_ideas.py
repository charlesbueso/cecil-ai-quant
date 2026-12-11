"""Quant logic on synthetic prices: odds walk-forward and idea monitoring."""

from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from cecil import db, ideas
from cecil.tools import odds


def series(closes, spread=0.0):
    idx = pd.bdate_range("2026-01-01", periods=len(closes))
    c = np.array(closes, float)
    o = np.concatenate([c[:1], c[:-1]])  # opens at the previous close: no gaps
    return pd.DataFrame(
        {
            "Open": o,
            "High": np.maximum(o, c) * (1 + spread),
            "Low": np.minimum(o, c) * (1 - spread),
            "Close": c,
            "Volume": 1e7,
        },
        index=idx,
    )


def test_estimate_shrinks_history_more_on_longer_horizons():
    # The NET case: 61% raw history on a 60-day plan, average stock ~30%.
    e60 = odds.estimate(61.0, 30.0, 60, 0.20, 0.12)
    assert e60["target_first_pct"] == 45.5 and e60["break_even_pct"] == 37.5 and e60["has_edge"]
    e10 = odds.estimate(61.0, 30.0, 10, 0.20, 0.12)
    assert e10["target_first_pct"] > e60["target_first_pct"]  # short horizons keep more
    below = odds.estimate(20.0, 30.0, 10, 0.10, 0.05)
    assert 20 < below["target_first_pct"] < 30 and not below["has_edge"]  # pulled up, still poor


def test_screen_quotes_an_estimate_for_every_row(monkeypatch):
    rng = np.random.default_rng(0)
    data = {}
    for t, drift in (("AAA", 0.004), ("BBB", 0.0), ("SPY", 0.0005)):
        c = 100 * np.exp(np.cumsum(drift + rng.normal(0, 0.02, 520)))
        df = series(c, 0.01)
        df["Volume"] = 1e7  # $1B a day: liquid
        data[t] = df
    monkeypatch.setattr(odds, "_download_universe", lambda: data)
    r = odds.screen_trade_setups(10, 10, 5)
    for row in r["top"]:
        est = row["estimate"]
        assert est["raw_history_pct"] == row["score"]
        assert est["break_even_pct"] == 33.3
        # pulled toward the stock average (AAA and BBB, never the ETF)
        lo, hi = sorted([row["score"], est["universe_avg_pct"]])
        assert lo <= est["target_first_pct"] <= hi


def test_steady_rise_hits_target_before_stop():
    df = series([100 * 1.02**i for i in range(300)])
    o = odds._outcomes(df, horizon=10, target=0.10, stop=0.05)
    assert o["target_before_stop_pct"] == 100.0 and o["stop_first_pct"] == 0.0


def test_steady_fall_hits_stop():
    df = series([100 * 0.98**i for i in range(300)])
    o = odds._outcomes(df, horizon=10, target=0.10, stop=0.05)
    assert o["stop_first_pct"] == 100.0 and o["expected_value_per_trade_pct"] < 0


def test_same_day_target_and_stop_counts_as_stop():
    flat = [100.0] * 300
    df = series(flat)
    df.loc[df.index[1], "High"] = 120.0  # day 1 touches both
    df.loc[df.index[1], "Low"] = 80.0
    o = odds._outcomes(df.iloc[:80], horizon=5, target=0.10, stop=0.05)
    # the start day right before the spike must be a stop, not a win
    assert o["stop_first_pct"] > 0 and o["target_before_stop_pct"] == 0.0


def test_odds_input_validation():
    with pytest.raises(odds.DataError):
        odds._check(1, 10, 5)
    with pytest.raises(odds.DataError):
        odds._check(10, 500, 5)


def _follow(monkeypatch, entry=100.0, target=110.0, stop=95.0, days_ago=5):
    monkeypatch.setattr(ideas, "_last_close", lambda t: 400.0)
    uid = db.query_one("SELECT id FROM users")["id"]
    i = ideas.follow(uid, ticker="MU", entry=entry, target=target, stop=stop, source="manual")
    created = datetime(2026, 1, 1, 21, tzinfo=UTC)  # after the close of the first bar
    db.execute(
        "UPDATE ideas SET created_at = ? WHERE id = ?", (created.strftime("%Y-%m-%dT%H:%M:%S.%fZ"), i["id"])
    )
    return uid, i


def _bars(monkeypatch, closes, spread=0.01):
    df = series(closes, spread)
    monkeypatch.setattr(ideas, "_bars", lambda tickers, since: {"MU": df, "SPY": series([400] * len(closes))})


def test_monitor_target_alert(make_user, monkeypatch):
    make_user()
    _bars(monkeypatch, [100, 103, 106, 111, 112])
    uid, i = _follow(monkeypatch)
    assert ideas.monitor() == 1
    row = db.query_one("SELECT * FROM ideas WHERE id = ?", (i["id"],))
    assert row["status"] == "target" and row["close_price"] == 110.0
    note = db.query_one("SELECT title, link FROM notifications WHERE user_id = ?", (uid,))
    assert note["title"].startswith("🎯 MU") and note["link"] == f"/ideas/?id={i['id']}"


def test_monitor_stop_and_halfway(make_user, monkeypatch):
    make_user()
    _bars(monkeypatch, [100, 106, 106, 106], spread=0.001)
    uid, i = _follow(monkeypatch)
    ideas.monitor()
    titles = [n["title"] for n in db.query("SELECT title FROM notifications WHERE user_id = ?", (uid,))]
    assert any("medio camino" in t for t in titles)
    ideas.monitor()  # halfway is only announced once
    assert len(db.query("SELECT 1 FROM notifications WHERE user_id = ?", (uid,))) == 1
    _bars(monkeypatch, [100, 106, 90, 90])
    ideas.monitor()
    assert db.query_one("SELECT status FROM ideas WHERE id = ?", (i["id"],))["status"] == "stop"


def test_monitor_gap_through_stop_fills_at_the_open(make_user, monkeypatch):
    """A stock that opens below the stop exits at the open, not at the (better) stop price."""
    make_user()
    df = series([100, 101, 88, 87])
    df.loc[df.index[2], ["Open", "High", "Low"]] = [89.0, 89.5, 87.5]  # gapped from 101 to 89
    spy = series([400, 401, 390, 395])
    monkeypatch.setattr(ideas, "_bars", lambda tickers, since: {"MU": df, "SPY": spy})
    uid, i = _follow(monkeypatch)
    ideas.monitor()
    row = db.query_one("SELECT status, close_price, spy_close FROM ideas WHERE id = ?", (i["id"],))
    assert row["status"] == "stop" and row["close_price"] == 89.0
    assert row["spy_close"] == 390.0  # the S&P on the exit day, not the latest close


def test_monitor_expiry(make_user, monkeypatch):
    make_user()
    _bars(monkeypatch, [100, 101, 102])
    uid, i = _follow(monkeypatch)
    past = (datetime.now(UTC) - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    db.execute("UPDATE ideas SET expires_at = ? WHERE id = ?", (past, i["id"]))
    ideas.monitor()
    row = db.query_one("SELECT status, close_price FROM ideas WHERE id = ?", (i["id"],))
    assert row["status"] == "expired" and row["close_price"] == 102


def test_follow_validates_and_dedupes(make_user, monkeypatch):
    monkeypatch.setattr(ideas, "_last_close", lambda t: 400.0)
    uid = make_user()
    with pytest.raises(odds.DataError):
        ideas.follow(uid, ticker="MU", entry=100, target=90, stop=95)
    a = ideas.follow(uid, ticker="MU", entry=100, target=110, stop=95)
    b = ideas.follow(uid, ticker="MU", entry=100, target=110, stop=95)
    assert a["id"] == b["id"]


def test_stats(make_user, monkeypatch):
    monkeypatch.setattr(ideas, "_last_close", lambda t: 400.0)
    uid = make_user()
    for tk, status, close in (("A", "target", 110), ("B", "stop", 95), ("C", "expired", 101)):
        i = ideas.follow(uid, ticker=tk, entry=100, target=110, stop=95)
        db.execute(
            "UPDATE ideas SET status = ?, close_price = ?, spy_close = 400 WHERE id = ?",
            (status, close, i["id"]),
        )
    s = ideas.for_user(uid)["stats"]
    assert s["closed"] == 3 and s["targets"] == 1 and s["stops"] == 1
    assert s["win_rate_pct"] == pytest.approx(66.7) and s["avg_return_pct"] == pytest.approx(2.0)
