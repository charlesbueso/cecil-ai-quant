"""Accounts: login, throttling, invites, access recovery, password/email changes."""

from cecil import auth, db


def test_login_and_me(client, make_user, login):
    make_user("ana@test.io", "ana-password-123", "Ana")
    h = login("ANA@test.io".lower(), "ana-password-123")
    me = client.get("/api/me", headers=h).json()
    assert me["email"] == "ana@test.io" and me["currency"] == "MXN" and me["onboarded"] is False


def test_wrong_password_is_generic_and_throttled(client, make_user):
    make_user("ana@test.io", "ana-password-123")
    codes = [
        client.post("/api/auth/login", json={"email": "ana@test.io", "password": "nope-nope-1"})
        for _ in range(9)
    ]
    assert codes[0].status_code == 401
    assert "incorrect" in codes[0].json()["detail"]
    assert codes[-1].status_code == 401 and "Too many" in codes[-1].json()["detail"]


def test_unknown_email_same_error_as_wrong_password(client, make_user):
    make_user("ana@test.io", "ana-password-123")
    a = client.post("/api/auth/login", json={"email": "ana@test.io", "password": "wrong-pass-1"})
    b = client.post("/api/auth/login", json={"email": "ghost@test.io", "password": "wrong-pass-1"})
    assert a.status_code == b.status_code == 401 and a.json() == b.json()


def test_short_password_rejected():
    import pytest

    with pytest.raises(auth.AuthError):
        auth.hash_password("short")


def test_invite_flow_single_use(client, owner):
    url = client.post("/api/admin/invites", json={"note": "Ana"}, headers=owner).json()["url"]
    token = url.split("?t=")[1]
    assert client.get(f"/api/auth/invite/{token}").json()["valid"]
    body = {
        "token": token,
        "email": "ana@test.io",
        "password": "ana-password-123",
        "display_name": "Ana",
        "lang": "es",
    }
    assert client.post("/api/auth/accept-invite", json=body).status_code == 200
    again = client.post("/api/auth/accept-invite", json={**body, "email": "b@test.io"})
    assert again.status_code == 400


def test_recover_never_reveals_accounts(client, owner, make_user):
    make_user("ana@test.io", "ana-password-123", "Ana")
    known = client.post("/api/auth/recover", json={"email": "ana@test.io"})
    unknown = client.post("/api/auth/recover", json={"email": "ghost@test.io"})
    assert known.json() == unknown.json() == {"status": "ok"}
    reqs = client.get("/api/admin/access-requests", headers=owner).json()
    assert [r["email"] for r in reqs] == ["ana@test.io"]


def test_reset_link_greets_signs_in_and_changes_email(client, owner, make_user):
    uid = db.execute(
        "INSERT INTO users (email, password_hash, display_name, role) "
        "VALUES ('v1@test.io', '!none', 'Luis', 'friend')"
    )
    link = client.post(f"/api/admin/users/{uid}/reset", headers=owner).json()
    assert link["first_time"] and link["valid_hours"] == 168
    tok = link["url"].split("?t=")[1]
    assert client.get(f"/api/auth/reset/{tok}").json()["display_name"] == "Luis"
    r = client.post(
        "/api/auth/reset", json={"token": tok, "password": "luis-password-1", "email": "luis@test.io"}
    )
    assert r.status_code == 200 and r.json()["user"]["email"] == "luis@test.io"
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    assert client.get("/api/me", headers=h).status_code == 200
    assert client.post("/api/auth/reset", json={"token": tok, "password": "x" * 12}).status_code == 400


def test_a_new_access_link_replaces_the_unsent_one(client, owner):
    uid = db.execute(
        "INSERT INTO users (email, password_hash, display_name, role) "
        "VALUES ('eto@test.io', '!none', 'Eto', 'friend')"
    )
    old = client.post(f"/api/admin/users/{uid}/reset", headers=owner).json()["url"].split("?t=")[1]
    new = client.post(f"/api/admin/users/{uid}/reset", headers=owner).json()["url"].split("?t=")[1]
    assert client.get(f"/api/auth/reset/{old}").status_code == 404
    assert client.get(f"/api/auth/reset/{new}").json()["display_name"] == "Eto"


def test_imported_account_without_password_cannot_log_in(client):
    db.execute(
        "INSERT INTO users (email, password_hash, display_name, role) "
        "VALUES ('v1@test.io', '!none', 'Luis', 'friend')"
    )
    r = client.post("/api/auth/login", json={"email": "v1@test.io", "password": "!none"})
    assert r.status_code == 401


def test_v1_bcrypt_password_works_and_is_rehashed(client):
    import bcrypt

    h = bcrypt.hashpw(b"old-v1-password", bcrypt.gensalt()).decode()
    db.execute(
        "INSERT INTO users (email, password_hash, display_name, role) "
        "VALUES ('v1@test.io', ?, 'Luis', 'friend')",
        (h,),
    )
    assert (
        client.post(
            "/api/auth/login", json={"email": "v1@test.io", "password": "old-v1-password"}
        ).status_code
        == 200
    )
    stored = db.query_one("SELECT password_hash FROM users WHERE email = 'v1@test.io'")
    assert stored["password_hash"].startswith("$argon2")


def test_change_password_keeps_this_session_only(client, friend, login):
    other = login("friend@test.io", "friend-password-1")
    r = client.post(
        "/api/me/password", json={"current": "friend-password-1", "new": "brand-new-pass-1"}, headers=friend
    )
    assert r.status_code == 200
    assert client.get("/api/me", headers=friend).status_code == 200
    assert client.get("/api/me", headers=other).status_code == 401


def test_change_email_needs_password_and_unique(client, friend, make_user):
    make_user("taken@test.io", "taken-password-1", "T")
    assert (
        client.post(
            "/api/me/email", json={"email": "new@test.io", "password": "wrong"}, headers=friend
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/me/email", json={"email": "taken@test.io", "password": "friend-password-1"}, headers=friend
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/me/email", json={"email": "new@test.io", "password": "friend-password-1"}, headers=friend
        ).json()["email"]
        == "new@test.io"
    )


def test_logout_everywhere(client, friend):
    assert client.post("/api/me/logout-all", headers=friend).status_code == 200
    assert client.get("/api/me", headers=friend).status_code == 401


def test_disabled_user_is_locked_out(client, owner, friend):
    fid = db.query_one("SELECT id FROM users WHERE email = 'friend@test.io'")["id"]
    client.patch(f"/api/admin/users/{fid}", json={"disabled": True}, headers=owner)
    assert client.get("/api/me", headers=friend).status_code == 401
