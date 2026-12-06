"""Security layer: headers, rate limits, audit trail, error alerts, and abuse cases."""

import logging

import pytest

from cecil import db, security
from tests.conftest import text


def test_security_headers_on_api_and_pages(client):
    r = client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["cache-control"] == "no-store"
    assert "max-age" in r.headers["strict-transport-security"]
    assert "microphone=(self)" in r.headers["permissions-policy"]


def test_errors_also_carry_headers(client):
    r = client.get("/api/me")
    assert r.status_code == 401 and r.headers["x-frame-options"] == "DENY"


def test_chat_rate_limit_for_friends(client, friend, fake_claude, monkeypatch):
    monkeypatch.setattr(security, "CHAT_LIMITS", {"owner": [(100, 3600)], "friend": [(2, 3600)]})
    for _ in range(2):
        fake_claude.turns.append(([text("ok")], "end_turn"))
        assert client.post("/api/chat", json={"text": "hola"}, headers=friend).status_code == 200
    r = client.post("/api/chat", json={"text": "hola"}, headers=friend)
    assert r.status_code == 429 and int(r.headers["retry-after"]) > 0


def test_media_rate_limit(client, friend, monkeypatch):
    monkeypatch.setattr(security, "MEDIA_LIMITS", [(1, 3600)])
    client.post("/api/uploads", files={"file": ("x.txt", b"x", "text/plain")}, headers=friend)
    r = client.post("/api/uploads", files={"file": ("x.txt", b"x", "text/plain")}, headers=friend)
    assert r.status_code == 429


def test_auth_ip_limit_blocks_brute_force(client, make_user, monkeypatch):
    make_user()
    monkeypatch.setattr(security, "AUTH_IP_LIMITS", [(3, 900)])
    codes = [
        client.post(
            "/api/auth/login", json={"email": f"x{i}@test.io", "password": "wrong-pass-123"}
        ).status_code
        for i in range(4)
    ]
    assert codes == [401, 401, 401, 429]


def test_auth_global_ceiling_survives_spoofed_ips(client, monkeypatch):
    monkeypatch.setattr(security, "AUTH_GLOBAL_LIMITS", [(3, 900)])
    codes = [
        client.post(
            "/api/auth/login",
            json={"email": "a@test.io", "password": "wrong-pass-123"},
            headers={"X-Forwarded-For": f"10.0.0.{i}"},
        ).status_code
        for i in range(4)
    ]
    assert codes[-1] == 429


def test_audit_trail_records_logins_and_admin_actions(client, owner, make_user):
    client.post("/api/auth/login", json={"email": "owner@test.io", "password": "nope-nope-nope"})
    uid = make_user("ana@test.io", "ana-password-123", "Ana")
    client.post(f"/api/admin/users/{uid}/reset", headers=owner)
    actions = [r["action"] for r in db.query("SELECT action FROM audit_log ORDER BY id")]
    assert actions[:3] == ["login", "login_failed", "access_link_created"]
    audit = client.get("/api/admin/audit", headers=owner).json()
    assert audit["failed_logins_24h"] == 1 and audit["events"][0]["action"] == "access_link_created"


def test_audit_is_owner_only(client, friend):
    assert client.get("/api/admin/audit", headers=friend).status_code == 403


def test_audit_never_stores_passwords(client, make_user):
    make_user()
    client.post("/api/auth/login", json={"email": "friend@test.io", "password": "super-secret-guess"})
    dump = str(db.query("SELECT * FROM audit_log"))
    assert "super-secret-guess" not in dump


def test_error_alerts_reach_owner_once_per_hour(make_user):
    make_user("owner@test.io", "owner-password-1", "Owner", "owner")
    handler = security.OwnerAlertHandler()
    lg = logging.getLogger("alerts-under-test")
    lg.addHandler(handler)
    try:
        for _ in range(3):
            lg.error("yahoo returned garbage for %s", "MU")
    finally:
        lg.removeHandler(handler)
    rows = db.query("SELECT title, body FROM notifications WHERE kind = 'alert'")
    assert len(rows) == 1 and "garbage" in rows[0]["body"]


@pytest.mark.parametrize(
    "path",
    [
        "/api/../../etc/passwd",
        "/api/uploads/1%2F..%2F..%2Fcecil.sqlite3",
        "/api/uploads/../cecil.sqlite3",
    ],
)
def test_path_traversal_never_leaks_files(client, friend, path):
    r = client.get(path, headers=friend)
    assert r.status_code in (400, 401, 403, 404, 405, 422)
    assert b"SQLite" not in r.content


def test_sql_injection_in_login_is_inert(client, make_user):
    make_user()
    r = client.post("/api/auth/login", json={"email": "' OR 1=1 --", "password": "x' OR '1'='1"})
    assert r.status_code in (401, 422)
    assert db.query_one("SELECT COUNT(*) n FROM users")["n"] == 1


def test_oversized_message_rejected(client, friend, fake_claude):
    r = client.post("/api/chat", json={"text": "a" * 200_000}, headers=friend)
    assert r.status_code == 422


def test_session_token_is_not_accepted_in_query(client, friend):
    token = friend["Authorization"].split()[1]
    assert client.get(f"/api/me?token={token}").status_code == 401


def test_vercel_headers_match_api_headers():
    import json
    from pathlib import Path

    cfg = json.loads((Path(__file__).parents[2] / "web" / "vercel.json").read_text(encoding="utf-8"))
    site = next(h for h in cfg["headers"] if h["source"] == "/(.*)")
    got = {x["key"]: x["value"] for x in site["headers"]}
    assert got == {**security.HEADERS, "Content-Security-Policy": security.CSP}


def test_oversized_body_rejected_before_reading(client, friend):
    big = {"Content-Length": str(security.MAX_BODY_BYTES + 1), **friend}
    r = client.post("/api/uploads", headers=big, content=b"x")
    assert r.status_code == 413 and r.headers["x-frame-options"] == "DENY"


def test_garbage_content_length_is_a_400(client):
    r = client.post("/api/auth/login", headers={"Content-Length": "lots"}, content=b"{}")
    assert r.status_code == 400
