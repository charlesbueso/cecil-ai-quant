"""Export Cecil v1 users + conversations from Supabase to a JSON file for `cecil import-v1`.

Run on the PC (where the v1 .env with Supabase keys lives):
    python scripts/export_v1_supabase.py ../.env out.json

Reads SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY. If SUPABASE_DB_URL (a Postgres
connection string) is also set, it exports the users' bcrypt password hashes too, so
they can sign in to Cecil 2.0 with the same password. The output contains personal
data: keep it out of git and delete it after the import.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx


def read_env(path: Path) -> dict[str, str]:
    env = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def fetch_all(client: httpx.Client, url: str, table: str, select: str) -> list[dict]:
    rows, start, page = [], 0, 1000
    while True:
        r = client.get(f"{url}/rest/v1/{table}?select={select}&order=created_at",
                       headers={"Range": f"{start}-{start + page - 1}"})
        r.raise_for_status()
        batch = r.json()
        rows += batch
        if len(batch) < page:
            return rows
        start += page


def main(env_path: str, out_path: str) -> None:
    env = read_env(Path(env_path))
    url, key = env["SUPABASE_URL"].rstrip("/"), env["SUPABASE_SERVICE_ROLE_KEY"]
    client = httpx.Client(headers={"apikey": key, "Authorization": f"Bearer {key}"}, timeout=60)

    auth_users = []
    page = 1
    while True:
        r = client.get(f"{url}/auth/v1/admin/users", params={"page": page, "per_page": 200})
        r.raise_for_status()
        batch = r.json().get("users", [])
        auth_users += batch
        if len(batch) < 200:
            break
        page += 1
    profiles = {p["id"]: p for p in fetch_all(client, url, "profiles", "id,email,display_name")}

    hashes: dict[str, str] = {}
    if env.get("SUPABASE_DB_URL"):
        import psycopg

        with psycopg.connect(env["SUPABASE_DB_URL"], connect_timeout=20) as conn:
            for uid, h in conn.execute("select id::text, encrypted_password from auth.users"):
                if h and h.startswith("$2"):
                    hashes[uid] = h

    users = []
    for u in auth_users:
        meta = u.get("user_metadata") or {}
        prof = profiles.get(u["id"], {})
        users.append({
            "id": u["id"],
            "email": u.get("email"),
            "display_name": prof.get("display_name") or meta.get("display_name")
            or meta.get("full_name"),
            "created_at": u.get("created_at"),
            "password_hash": hashes.get(u["id"]),
        })

    data = {
        "users": users,
        "conversations": fetch_all(client, url, "conversations", "id,user_id,title,created_at,updated_at"),
        "messages": fetch_all(client, url, "messages", "id,conversation_id,role,content,metadata,created_at"),
    }
    Path(out_path).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print(f"exported {len(users)} users ({len(hashes)} with passwords), "
          f"{len(data['conversations'])} conversations, {len(data['messages'])} messages")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
