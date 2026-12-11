"""Profile, morning brief, v1 import, analytics, push, uploads and migrations."""

import io
import json
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from cecil import analytics, brief, db, import_v1, profile, push, today

MX = ZoneInfo("America/Mexico_City")


def test_migrations_apply_on_fresh_db():
    names = [r["name"] for r in db.query("SELECT name FROM schema_migrations ORDER BY name")]
    assert names[0] == "001_init.sql" and len(names) >= 8
    tables = {r["name"] for r in db.query("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"turns", "ideas", "push_subscriptions", "access_requests", "user_profile"} <= tables


def test_profile_multi_select_to_facts(make_user):
    uid = make_user()
    saved = profile.save(
        uid, {"style": ["swing", "options", "bogus"], "experience": ["pro", "starting"], "portfolio": "skip"}
    )
    assert saved["style"] == ["swing", "options"] and saved["experience"] == ["pro"]
    facts = {r["category"]: r["fact"] for r in db.query("SELECT category, fact FROM user_facts")}
    assert "swing trading" in facts["profile:style"] and "profile:portfolio" not in facts


def test_profile_api_roundtrip(client, friend):
    r = client.put("/api/me/profile", json={"answers": {"markets": ["us", "crypto"]}}, headers=friend)
    assert r.json()["answers"]["markets"] == ["us", "crypto"]
    assert client.get("/api/me/profile", headers=friend).json()["answers"]["markets"] == ["us", "crypto"]


def _fake_today(monkeypatch):
    snap = {
        "ready": True,
        "pulse": [
            {"symbol": "^GSPC", "change_pct": -1.2, "last": 7000},
            {"symbol": "MXN=X", "change_pct": 0.1, "last": 19.5},
        ],
        "setups": {"items": [{"ticker": "MU", "win_pct": 41.6}]},
    }
    monkeypatch.setattr(today, "snapshot", lambda lang: snap)


def test_brief_once_per_market_day(make_user, monkeypatch):
    _fake_today(monkeypatch)
    uid = make_user()
    db.execute("UPDATE users SET onboarded_at = '2026-01-01' WHERE id = ?", (uid,))
    mon = datetime(2026, 12, 7, 8, 0, tzinfo=MX)
    assert brief.maybe_send(mon) == 1
    assert brief.maybe_send(mon.replace(minute=40)) == 0
    assert brief.maybe_send(datetime(2026, 12, 5, 8, 0, tzinfo=MX)) == 0  # Saturday
    assert brief.maybe_send(datetime(2026, 12, 8, 6, 0, tzinfo=MX)) == 0  # too early
    n = db.query_one("SELECT title, body FROM notifications WHERE kind = 'brief'")
    assert "S&P 500 -1.2%" in n["body"] and "ideas del día: MU" in n["body"]


def test_import_v1_idempotent_and_links_owner(tmp_path, make_user):
    make_user("owner@test.io", "owner-password-1", "Owner", "owner")
    data = {
        "users": [
            {"id": "u1", "email": "OWNER@test.io", "display_name": "Owner"},
            {"id": "u2", "email": "ana@test.io", "display_name": "Ana", "password_hash": None},
        ],
        "conversations": [
            {"id": "c1", "user_id": "u2", "title": "Hola", "created_at": "2026-02-01T00:00:00+00:00"}
        ],
        "messages": [
            {
                "conversation_id": "c1",
                "role": "user",
                "content": "¿Compro MU?",
                "created_at": "2026-02-01T00:00:01+00:00",
            },
            {
                "conversation_id": "c1",
                "role": "user",
                "content": "¿Y AMD?",
                "created_at": "2026-02-01T00:00:02+00:00",
            },
        ],
    }
    f = tmp_path / "v1.json"
    f.write_text(json.dumps(data), encoding="utf-8")
    first = import_v1.run(f)
    assert first["users_created"] == 1 and first["users_linked"] == 1 and first["conversations"] == 1
    assert import_v1.run(f)["conversations"] == 0
    roles = [r["role"] for r in db.query("SELECT role FROM messages ORDER BY id")]
    assert roles == ["user", "assistant", "user", "assistant"]  # placeholders keep alternation


def test_analytics_dashboard_and_privacy(client, owner, friend):
    db.execute(
        "INSERT INTO turns (user_id, status, route, cost_usd, ms) VALUES (2, 'ok', 'quick', 0.03, 5000)"
    )
    db.execute(
        "INSERT INTO usage (user_id, purpose, model, input_tokens, output_tokens, "
        "cache_write_tokens, cache_read_tokens, cost_usd, turn_id) "
        "VALUES (2, 'chat', 'claude-sonnet-5-5', 10, 1000, 2000, 5000, 0.0155, 1)"
    )
    d = client.get("/api/admin/analytics?days=7", headers=owner).json()
    assert d["totals"]["answers"] == 1 and d["by_route"][0]["route"] == "quick"
    assert d["cost_parts"]["output"] == pytest.approx(0.01)
    assert d["totals"]["cache_savings_usd"] > 0
    assert analytics.backfill_turns() == 0


def test_push_subscription_validation(make_user):
    uid = make_user()
    with pytest.raises(ValueError):
        push.subscribe(uid, {"endpoint": "http://evil.example/x", "keys": {"p256dh": "a", "auth": "b"}})
    push.subscribe(uid, {"endpoint": "https://fcm.googleapis.com/x", "keys": {"p256dh": "a", "auth": "b"}})
    push.subscribe(uid, {"endpoint": "https://fcm.googleapis.com/x", "keys": {"p256dh": "c", "auth": "d"}})
    assert push.count(uid) == 1


def test_upload_rejects_non_images_and_strips_metadata(client, friend):
    bad = client.post("/api/uploads", files={"file": ("x.txt", b"hello", "text/plain")}, headers=friend)
    assert bad.status_code == 400
    fake = client.post(
        "/api/uploads", files={"file": ("x.png", b"not an image", "image/png")}, headers=friend
    )
    assert fake.status_code == 400
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (4000, 3000), "blue").save(buf, "JPEG")
    up = client.post(
        "/api/uploads", files={"file": ("big.jpg", buf.getvalue(), "image/jpeg")}, headers=friend
    )
    assert up.status_code == 200
    raw = client.get(f"/api/uploads/{up.json()['id']}", headers=friend).content
    assert max(Image.open(io.BytesIO(raw)).size) <= 1568


def test_upload_big_photos_decode_small_and_keep_rotation(client, friend):
    """A 50 MP phone photo froze the Pi (full decode); JPEGs now decode scaled down."""
    from PIL import Image

    from cecil.api import media

    # A portrait phone photo: stored landscape with EXIF orientation 6 (rotate 90°).
    buf = io.BytesIO()
    exif = Image.Exif()
    exif[0x0112] = 6
    Image.new("RGB", (8160, 6120), "green").save(buf, "JPEG", exif=exif)
    up = client.post("/api/uploads", files={"file": ("p.jpg", buf.getvalue(), "image/jpeg")}, headers=friend)
    assert up.status_code == 200
    raw = client.get(f"/api/uploads/{up.json()['id']}", headers=friend).content
    w, h = Image.open(io.BytesIO(raw)).size
    assert h > w and max(w, h) <= 1568  # rotated upright, shrunk

    # Formats that can't decode scaled down are refused by size before any pixel is read.
    huge = io.BytesIO()
    Image.new("1", (6000, 5000)).save(huge, "PNG")  # 30 MP, tiny file
    assert 6000 * 5000 > media.MAX_DECODE_PIXELS
    r = client.post("/api/uploads", files={"file": ("h.png", huge.getvalue(), "image/png")}, headers=friend)
    assert r.status_code == 400 and "too large" in r.json()["detail"]


def test_health_is_public(client):
    assert client.get("/api/health").json()["status"] == "ok"


def test_background_jobs_alert_only_on_persistent_failure(caplog):
    """One failed download at boot used to page the owner ("setups refresh failed")."""
    import logging

    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        raise RuntimeError("DNS not ready")

    today._fails.clear()
    with caplog.at_level(logging.INFO, logger="cecil.today"):
        for _ in range(today.FAILS_BEFORE_ALERT - 1):
            assert today._run("job", flaky) is False
        assert not [r for r in caplog.records if r.levelno >= logging.ERROR]
        assert today._run("job", flaky) is False  # third in a row: now it's a real problem
        errors = [r for r in caplog.records if r.levelno >= logging.ERROR]
        assert len(errors) == 1 and "3 times in a row" in errors[0].getMessage()
        assert today._run("job", lambda: None) is True
    assert today._fails["job"] == 0 and calls["n"] == 3
    assert any("recovered" in r.getMessage() for r in caplog.records)
