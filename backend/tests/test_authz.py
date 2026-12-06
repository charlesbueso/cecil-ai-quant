"""Authorization: owner-only areas and strict isolation between users."""

import pytest

from cecil import db, ideas

OWNER_ONLY = [
    ("get", "/api/admin/users"),
    ("get", "/api/admin/usage"),
    ("get", "/api/admin/analytics"),
    ("get", "/api/admin/analytics/users/1"),
    ("get", "/api/admin/analytics/conversations/1"),
    ("get", "/api/admin/access-requests"),
    ("post", "/api/admin/invites"),
    ("post", "/api/admin/users/1/reset"),
]


@pytest.mark.parametrize("method,path", OWNER_ONLY)
def test_friends_cannot_reach_owner_endpoints(client, owner, friend, method, path):
    kw = {"json": {}} if method == "post" else {}
    assert getattr(client, method)(path, headers=friend, **kw).status_code == 403


@pytest.mark.parametrize(
    "method,path",
    OWNER_ONLY
    + [("get", "/api/me"), ("get", "/api/ideas"), ("get", "/api/conversations"), ("get", "/api/today")],
)
def test_anonymous_is_rejected(client, method, path):
    kw = {"json": {}} if method == "post" else {}
    assert getattr(client, method)(path, **kw).status_code == 401


def test_conversations_are_private(client, owner, friend):
    oid = db.query_one("SELECT id FROM users WHERE role = 'owner'")["id"]
    cid = db.execute(
        "INSERT INTO conversations (user_id, title, system_prompt) VALUES (?,?,?)", (oid, "secret", "x")
    )
    assert client.get(f"/api/conversations/{cid}", headers=friend).status_code == 404
    assert client.delete(f"/api/conversations/{cid}", headers=friend).status_code == 404
    assert client.patch(f"/api/conversations/{cid}", json={"title": "x"}, headers=friend).status_code == 404
    assert client.get("/api/conversations", headers=friend).json() == []


def test_uploads_are_private(client, owner, friend):
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (20, 20), "red").save(buf, "PNG")
    up = client.post(
        "/api/uploads", files={"file": ("a.png", buf.getvalue(), "image/png")}, headers=owner
    ).json()
    assert client.get(f"/api/uploads/{up['id']}", headers=owner).status_code == 200
    assert client.get(f"/api/uploads/{up['id']}", headers=friend).status_code == 404


def test_followed_ideas_are_private(client, owner, friend, monkeypatch):
    monkeypatch.setattr(ideas, "_last_close", lambda t: 100.0)
    oid = db.query_one("SELECT id FROM users WHERE role = 'owner'")["id"]
    idea = ideas.follow(oid, ticker="AAPL", entry=100, target=110, stop=95, source="manual")
    assert client.get("/api/ideas", headers=friend).json()["ideas"] == []
    assert client.delete(f"/api/ideas/{idea['id']}", headers=friend).status_code == 404


def test_track_record_has_no_personal_data(client, friend, monkeypatch):
    monkeypatch.setattr(ideas, "_last_close", lambda t: 100.0)
    rec = ideas.create_rec(
        user_id=1,
        conversation_id=None,
        turn_id=None,
        ticker="AAPL",
        action="buy",
        entry=100,
        target=110,
        stop=95,
        horizon_days=10,
        conviction="high",
        thesis="x",
        win_pct=40,
    )
    db.execute("UPDATE ideas SET status = 'target', close_price = 110 WHERE id = ?", (rec["id"],))
    body = client.get("/api/track-record", headers=friend).json()
    assert body["stats"]["targets"] == 1
    assert all("user_id" not in r and "thesis" not in r for r in body["recent"])


def test_owner_cannot_disable_self(client, owner):
    oid = db.query_one("SELECT id FROM users WHERE role = 'owner'")["id"]
    assert client.patch(f"/api/admin/users/{oid}", json={"disabled": True}, headers=owner).status_code == 400
