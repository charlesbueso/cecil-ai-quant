"""Today's rotating strategies and the market store they read (synthetic prices, no network)."""

from datetime import date

import numpy as np
import pandas as pd

from cecil import db, ideas, marketstore, strategies

N_DAYS = 300


def _store(paths: dict[str, np.ndarray], volume: dict[str, float] | None = None) -> marketstore.Store:
    dates = np.array(pd.bdate_range("2025-09-01", periods=N_DAYS).values, dtype="datetime64[D]")
    tickers = list(paths)
    c = np.column_stack([paths[t] for t in tickers]).astype(np.float32)
    vol = np.column_stack([np.full(N_DAYS, (volume or {}).get(t, 1e7)) for t in tickers]).astype(np.float32)
    return marketstore.Store(
        dates=dates,
        tickers=tickers,
        data={"Open": c, "High": c * 1.01, "Low": c * 0.99, "Close": c, "Volume": vol},
    )


def _paths() -> dict[str, np.ndarray]:
    up = 50 * 1.008 ** np.arange(N_DAYS)
    peak = 50 * 1.012 ** np.arange(N_DAYS - 21)
    week = np.array([0.98, 0.96, 0.95, 0.94, 0.94])
    return {
        "NVDA": np.concatenate([peak, np.full(21, peak[-1])]),  # a year's winner, flat last month
        "AAPL": np.concatenate([up[:-5], up[-6] * week]),  # dipped this week
        "MSFT": 200 * 0.995 ** np.arange(N_DAYS),  # downtrend: never a buy here
        "SPY": 100 * 1.02 ** np.arange(N_DAYS),  # an ETF: never picked
        "KO": 60 * 1.015 ** np.arange(N_DAYS),  # strong, but illiquid in this test
    }


def test_rotation_changes_every_weekday():
    mon = date(2026, 12, 7)
    days = [strategies.of_day(mon.replace(day=mon.day + k))[0] for k in range(5)]
    assert days[:4] == list(strategies.ROTATION) and days[4] == days[0]
    assert len(set(days)) == 4  # a different strategy each day
    # the rest of the rotation follows today's, so nothing is ever skipped
    assert sorted(strategies.of_day(mon)) == sorted(strategies.ROTATION)


def test_momentum_ranks_the_years_winners_and_skips_etfs_illiquid_and_downtrends():
    s = _store(_paths(), volume={"KO": 1000})
    got = strategies.picks("momentum", store=s)
    assert [p["ticker"] for p in got] == ["NVDA", "AAPL"]
    p = got[0]
    assert p["days"] == 60 and p["stop"] < p["entry"] < p["target"]
    # volatility-scaled plan: the target is twice the stop distance
    assert abs(p["up_pct"] - 2 * p["down_pct"]) < 0.11 and 2 <= p["down_pct"] <= 25
    assert p["signal"]["mom_12_1_pct"] > 100


def test_rebound_buys_this_weeks_biggest_drop_in_an_uptrend():
    got = strategies.picks("rebound", store=_store(_paths(), volume={"KO": 1000, "AAPL": 1e9}))
    assert got[0]["ticker"] == "AAPL" and got[0]["signal"]["ret5_pct"] < -4


def test_highs_needs_to_be_near_the_52_week_high():
    got = [p["ticker"] for p in strategies.picks("highs", store=_store(_paths(), volume={"KO": 1000}))]
    assert "NVDA" in got and "AAPL" not in got and "MSFT" not in got


def test_delisted_stocks_are_skipped():
    paths = _paths()
    paths["NVDA"] = paths["NVDA"].copy()
    paths["NVDA"][-5:] = np.nan  # stopped trading
    got = [p["ticker"] for p in strategies.picks("momentum", store=_store(paths, volume={"KO": 1000}))]
    assert "NVDA" not in got


def test_today_falls_through_to_a_strategy_with_picks(monkeypatch):
    monkeypatch.setattr(
        strategies,
        "picks",
        lambda sid, n=3, store=None: (
            []
            if sid == "momentum"
            else [{"ticker": "AAPL", "entry": 1, "target": 2, "stop": 0.5, "days": 10}]
        ),
    )
    out = strategies.today(date(2026, 12, 7))  # Monday: momentum, which has nothing today
    assert out["strategy"] == "streak" and out["rotation"][0] == "momentum"
    assert out["backtest"]["avg_pct"] == strategies.BACKTEST["streak"]["avg_pct"]


def test_store_merges_new_days_and_new_tickers():
    old = _store({"AAPL": np.arange(1, N_DAYS + 1, dtype=float)})
    fresh = pd.DataFrame(
        {f: [500.0, 501.0] for f in marketstore.FIELDS},
        index=pd.to_datetime([str(old.dates[-1]), str(old.dates[-1] + 3)]),
    )
    new_t = pd.DataFrame({f: [7.0] for f in marketstore.FIELDS}, index=pd.to_datetime([str(old.dates[-1])]))
    s = marketstore._merge(old, ["AAPL", "NVDA"], {"AAPL": fresh, "NVDA": new_t})
    assert len(s.dates) == N_DAYS + 1 and s.dates[-1] == old.dates[-1] + 3
    aapl = s.frame("AAPL")["Close"]
    assert aapl.iloc[0] == 1 and aapl.iloc[-2] == 500 and aapl.iloc[-1] == 501  # revised + appended
    assert s.frame("NVDA")["Close"].tolist() == [7.0]
    assert s.data["Close"].dtype == np.float32


def test_store_round_trips_through_disk(monkeypatch, tmp_path):
    monkeypatch.setattr(marketstore, "_path", lambda: tmp_path / "market.npz")
    s = _store(_paths())
    marketstore._save(s)
    back = marketstore._load_disk()
    assert back.tickers == s.tickers and (back.dates == s.dates).all()
    assert np.array_equal(back.data["Close"], s.data["Close"], equal_nan=True)


def test_today_picks_enter_the_track_record_once(monkeypatch):
    monkeypatch.setattr(ideas, "_last_close", lambda t: 400.0)
    item = {"ticker": "NVDA", "entry": 100.0, "target": 120.0, "stop": 90.0, "days": 60, "win_pct": 38.7}
    assert ideas.record_today("momentum", [item]) == 1
    assert ideas.record_today("momentum", [item]) == 0  # still open: not recorded again
    assert ideas.record_today("highs", [item]) == 1  # another strategy is measured separately
    row = db.query_one("SELECT * FROM ideas WHERE source = 'today:momentum'")
    assert row["kind"] == "rec" and row["user_id"] is None and row["horizon_days"] == 60
    rec = ideas.track_record()
    assert set(rec["by_source"]) == {"today:momentum", "today:highs"}


def test_describe_source_names_the_strategy_and_its_rules():
    m = strategies.describe_source("today:momentum")
    assert "12-month momentum" in m and "200-day average" in m and "+4.27%" in m
    assert "experimental" in strategies.describe_source("today:rebound")
    assert "hot streak" in strategies.describe_source("today")
    assert strategies.describe_source("chat") == "a plan Cecil made in a chat"
    assert strategies.describe_source("today:nope") == "added by the user"


def test_store_refresh_runs_in_a_child_and_waits_for_memory(monkeypatch):
    calls = []
    monkeypatch.setattr(marketstore, "mem_available_mb", lambda: 100)
    monkeypatch.setattr(marketstore.subprocess, "run", lambda *a, **k: calls.append(a))
    assert marketstore.refresh_in_child() is False and not calls  # Pi short of memory: wait

    class Done:
        returncode, stdout, stderr = 0, "540 tickers x 560 days\n", ""

    monkeypatch.setattr(marketstore, "mem_available_mb", lambda: 300)
    monkeypatch.setattr(marketstore.subprocess, "run", lambda *a, **k: calls.append(a) or Done())
    monkeypatch.setattr(marketstore, "_load_disk", lambda: "fresh")
    assert marketstore.refresh_in_child() is True
    assert calls[0][0][1:] == ["-m", "cecil.marketstore"] and marketstore.get() == "fresh"
    marketstore._store = None
