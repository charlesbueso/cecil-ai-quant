"""Price and news alerts: validation, triggering on intraday bars, news batching, API, chat tools."""

from datetime import UTC, datetime, timedelta

import pandas as pd
import pytest
from conftest import sse_events, text, tool

from cecil import alerts, db
from cecil.tools.market import DataError

NOW_PX = 72.0


@pytest.fixture
def px(monkeypatch):
    monkeypatch.setattr(alerts, "price_now", lambda t: NOW_PX)


def bars(points, start=None):
    """5-minute bars from (high, low, close) tuples, starting `start` (UTC)."""
    start = start or datetime.now(UTC) + timedelta(minutes=5)
    idx = pd.DatetimeIndex([start + timedelta(minutes=5 * i) for i in range(len(points))])
    return pd.DataFrame(points, columns=["High", "Low", "Close"], index=idx)


def use_bars(monkeypatch, frames):
    monkeypatch.setattr(alerts, "_bars", lambda tickers: frames)


def notes(uid):
    return db.query("SELECT kind, title, body, link FROM notifications WHERE user_id = ? ORDER BY id", (uid,))


# ── Creating ─────────────────────────────────────────────────────────


def test_levels_must_be_on_the_right_side(make_user, px):
    uid = make_user()
    with pytest.raises(DataError, match="already at"):
        alerts.create(uid, ticker="SNOW", kind="above", price=70)
    with pytest.raises(DataError, match="already at"):
        alerts.create(uid, ticker="SNOW", kind="below", price=80)
    with pytest.raises(DataError, match="implausibly"):
        alerts.create(uid, ticker="SNOW", kind="below", price=1)
    a = alerts.create(uid, ticker="snow", kind="below", price=65, note="comprar barato")
    assert a["ticker"] == "SNOW" and a["ref_price"] == NOW_PX and a["status"] == "active"
    assert alerts.create(uid, ticker="SNOW", kind="below", price=65)["id"] == a["id"]  # no dupes


def test_mexican_tickers_are_set_and_reported_in_pesos(make_user, px, monkeypatch):
    uid = make_user()
    a = alerts.create(uid, ticker="AMX.MX", kind="above", price=80)
    assert a["currency"] == "MXN"
    use_bars(monkeypatch, {"AMX.MX": bars([(81, 79, 80.5)])})
    alerts.check_prices()
    n = notes(uid)[0]
    assert n["title"] == "🔔 AMX.MX subió a $80.00 MXN"
    assert "$80.00 MXN" in n["body"] and "USD" not in n["body"]
    assert alerts.create(uid, ticker="SNOW", kind="news")["currency"] == "USD"


def test_active_alert_limit(make_user, px, monkeypatch):
    monkeypatch.setattr(alerts, "MAX_ACTIVE", 2)
    uid = make_user()
    alerts.create(uid, ticker="SNOW", kind="below", price=60)
    alerts.create(uid, ticker="SNOW", kind="below", price=61)
    with pytest.raises(DataError, match="active alerts"):
        alerts.create(uid, ticker="SNOW", kind="below", price=62)


# ── Price checks ─────────────────────────────────────────────────────


def test_below_fires_once_with_the_touch_price(make_user, px, monkeypatch):
    uid = make_user()
    a = alerts.create(uid, ticker="SNOW", kind="below", price=65, note="comprar barato")
    use_bars(monkeypatch, {"SNOW": bars([(71, 69, 70), (68, 64.5, 66)])})
    assert alerts.check_prices() == 1
    row = db.query_one("SELECT * FROM alerts WHERE id = ?", (a["id"],))
    assert row["status"] == "triggered" and row["trigger_price"] == 65
    n = notes(uid)[0]
    assert n["kind"] == "price" and n["title"] == "🔔 SNOW bajó a $65.00"
    assert "comprar barato" in n["body"] and n["link"] == f"/ideas/?alert={a['id']}"
    assert alerts.check_prices() == 0 and len(notes(uid)) == 1


def test_gap_through_reports_the_real_price(make_user, px, monkeypatch):
    uid = make_user()
    alerts.create(uid, ticker="SNOW", kind="above", price=75)
    use_bars(monkeypatch, {"SNOW": bars([(80, 78, 79)])})  # opened above the level
    alerts.check_prices()
    assert db.query_one("SELECT trigger_price FROM alerts")["trigger_price"] == 78


def test_bars_before_the_alert_never_fire_it(make_user, px, monkeypatch):
    uid = make_user()
    alerts.create(uid, ticker="SNOW", kind="below", price=65)
    old = datetime.now(UTC) - timedelta(hours=2)
    use_bars(monkeypatch, {"SNOW": bars([(70, 60, 62)], start=old)})
    assert alerts.check_prices() == 0
    assert db.query_one("SELECT status, last_price FROM alerts")["last_price"] == 62


def test_expiry(make_user, px):
    uid = make_user()
    alerts.create(uid, ticker="SNOW", kind="news")
    assert alerts.expire(datetime.now(UTC) + timedelta(days=91)) == 1
    assert db.query_one("SELECT status FROM alerts")["status"] == "expired"


# ── News ─────────────────────────────────────────────────────────────


def test_news_only_announces_new_headlines_one_per_article(make_user, px, monkeypatch):
    feed = [{"title": "Old story", "url": "https://x.com/0", "publisher": "Reuters"}]
    monkeypatch.setattr(alerts, "_news_items", lambda t: list(feed))
    uid = make_user()
    alerts.create(uid, ticker="SNOW", kind="news")
    assert alerts.check_news() == 0  # what existed at creation is not news
    feed[:0] = [
        {"title": "SNOW beats", "url": "https://cnbc.com/1", "publisher": "CNBC"},
        {"title": "SNOW guides up", "url": "javascript:alert(1)", "publisher": None},
    ]
    assert alerts.check_news() == 1
    ns = notes(uid)
    assert [n["kind"] for n in ns] == ["news", "news"]
    # Newest headline is inserted last, so it sits on top of the inbox.
    assert ns[1]["title"] == "📰 SNOW: SNOW beats" and ns[1]["body"] == "CNBC"
    assert ns[1]["link"] == "https://cnbc.com/1"  # tapping opens the article itself
    alert_id = db.query_one("SELECT id FROM alerts")["id"]
    assert ns[0]["link"] == f"/ideas/?alert={alert_id}"  # unsafe URL: falls back to the alert
    assert not any("Old story" in n["title"] for n in ns)
    feed.insert(0, {"title": "Another", "url": "https://x.com/3"})
    assert alerts.check_news() == 0  # throttled: at most every 2 hours
    assert alerts.check_news(datetime.now(UTC) + timedelta(hours=3)) == 1
    assert notes(uid)[2]["title"] == "📰 SNOW: Another"


def test_news_batch_is_capped(make_user, px, monkeypatch):
    feed: list[dict] = []
    monkeypatch.setattr(alerts, "_news_items", lambda t: list(feed))
    uid = make_user()
    alerts.create(uid, ticker="SNOW", kind="news")
    feed[:] = [{"title": f"SNOW story {i}", "url": f"https://x.com/{i}"} for i in range(7)]
    assert alerts.check_news() == 1
    assert len(notes(uid)) == alerts.NEWS_PER_BATCH
    assert db.query_one("SELECT news_count FROM alerts")["news_count"] == 7


def test_only_headlines_about_the_company_count():
    about = alerts._about
    assert about("SNOW", "Snowflake Inc.", {"title": "Snowflake beats estimates"})
    assert about("SNOW", None, {"title": "Cloud stocks rally (SNOW)"})
    assert about("SNOW", None, {"title": "Why SNOW is moving today"})
    assert not about("SNOW", "Snowflake Inc.", {"title": "Celestica raises guidance on AI demand"})
    assert not about("SNOW", None, {"title": "Snowstorm hits the Northeast"})  # word, not substring
    assert about("AMX", "América Movil, S.A.B. de C.V.", {"title": "America Movil adds 2M subscribers"})
    assert not about("AMX", "América Movil, S.A.B. de C.V.", {"title": "Buffett letter: what to read"})
    assert about("BTC-USD", "Bitcoin USD", {"title": "Bitcoin slips below 90k"})


# ── API ──────────────────────────────────────────────────────────────


def test_api_create_list_cancel_and_isolation(client, friend, make_user, login, px):
    r = client.post("/api/alerts", json={"ticker": "SNOW", "kind": "below", "price": 65}, headers=friend)
    assert r.status_code == 200, r.text
    aid = r.json()["id"]
    assert [a["id"] for a in client.get("/api/alerts", headers=friend).json()] == [aid]
    bad = client.post("/api/alerts", json={"ticker": "SNOW", "kind": "above", "price": 65}, headers=friend)
    assert bad.status_code == 400 and "already at" in bad.json()["detail"]
    make_user("other@test.io", "other-password-1", "Other")
    other = login("other@test.io", "other-password-1")
    assert client.get("/api/alerts", headers=other).json() == []
    assert client.delete(f"/api/alerts/{aid}", headers=other).status_code == 404
    assert client.delete(f"/api/alerts/{aid}", headers=friend).json()["status"] == "cancelled"
    assert client.get("/api/alerts", headers=friend).json() == []


# ── Chat ─────────────────────────────────────────────────────────────


def chat(client, headers, msg):
    with client.stream("POST", "/api/chat", json={"text": msg, "attachments": []}, headers=headers) as r:
        assert r.status_code == 200
        return sse_events(r)


def test_chat_creates_alert_card_and_cecil_sees_it(client, friend, fake_claude, px):
    fake_claude.turns = [
        (
            [
                tool(
                    "create_alert", {"ticker": "SNOW", "kind": "below", "price": 65, "note": "comprar barato"}
                )
            ],
            "tool_use",
        ),
        ([text("Listo, te aviso cuando SNOW baje a $65.")], "end_turn"),
    ]
    evs = chat(client, friend, "Avísame cuando SNOW llegue a 65 usd")
    card = next(e for e in evs if e["type"] == "alert")["alert"]
    assert card["kind"] == "below" and card["price"] == 65
    first_notes = fake_claude.calls[1]["messages"][-1]["content"]
    assert "call create_alert" in first_notes and "no active alerts" in first_notes
    tool_result = fake_claude.calls[2]["messages"][-1]["content"][0]["content"]
    assert f"Alert #{card['id']} is active" in tool_result

    cid = evs[-1]["conversation_id"]
    msgs = client.get(f"/api/conversations/{cid}", headers=friend).json()["messages"]
    assert msgs[-1]["alerts"][0]["id"] == card["id"]  # the card survives a reload

    fake_claude.turns = [
        ([tool("cancel_alert", {"ticker": "SNOW", "kind": "any"})], "tool_use"),
        ([text("Cancelada.")], "end_turn"),
    ]
    evs = chat(client, friend, "Ya no me avises de SNOW")
    assert f"#{card['id']} SNOW below" in fake_claude.calls[-1]["messages"][-1]["content"][0]["content"]
    second_notes = fake_claude.calls[-2]["messages"][-1]["content"]
    assert f"#{card['id']} SNOW falls to $65.00 (comprar barato)" in second_notes
    assert db.query_one("SELECT status FROM alerts")["status"] == "cancelled"


def test_failed_alert_is_an_error_cecil_can_explain(client, friend, fake_claude, px):
    fake_claude.turns = [
        ([tool("create_alert", {"ticker": "SNOW", "kind": "above", "price": 60, "note": ""})], "tool_use"),
        ([text("SNOW ya está arriba de 60.")], "end_turn"),
    ]
    evs = chat(client, friend, "Avísame cuando SNOW suba a 60")
    assert not any(e["type"] == "alert" for e in evs)
    result = fake_claude.calls[2]["messages"][-1]["content"][0]
    assert result["is_error"] and "already at" in result["content"]
    assert db.query_one("SELECT COUNT(*) n FROM alerts")["n"] == 0
