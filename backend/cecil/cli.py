"""Admin command line, run on the server:

  cecil serve                      start the API (used by systemd)
  cecil create-owner EMAIL NAME    create the owner account (asks for a password)
  cecil invite [--note TEXT]       print a friend invite link
  cecil reset-link EMAIL           print a password-reset link
  cecil backup DEST_DIR            write a consistent SQLite snapshot (nightly job)
  cecil import-v1 FILE.json        import users + conversations exported from Cecil v1
"""

from __future__ import annotations

import argparse
import getpass
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="cecil")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("serve")
    sp.add_argument("--host", default="127.0.0.1")
    sp.add_argument("--port", type=int, default=8000)

    co = sub.add_parser("create-owner")
    co.add_argument("email")
    co.add_argument("name")
    co.add_argument("--lang", default="es", choices=["en", "es"])

    iv = sub.add_parser("invite")
    iv.add_argument("--note", default="")

    rl = sub.add_parser("reset-link")
    rl.add_argument("email")

    bk = sub.add_parser("backup")
    bk.add_argument("dest", type=Path)
    bk.add_argument("--keep-daily", type=int, default=7)
    bk.add_argument("--keep-weekly", type=int, default=4)

    sub.add_parser("backfill-turns", help="attach pre-analytics usage rows to turns")
    sub.add_parser("vapid-keys", help="create Web Push keys in $CECIL_DATA_DIR/.env")

    im = sub.add_parser("import-v1", help="import users/conversations exported from Cecil v1")
    im.add_argument("file", type=Path)

    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

    from cecil import auth, db
    from cecil.config import get_settings, web_link

    s = get_settings()

    if args.cmd == "serve":
        import uvicorn

        uvicorn.run("cecil.api.app:app", host=args.host, port=args.port, workers=1,
                    proxy_headers=True, forwarded_allow_ips="127.0.0.1", log_level="info",
                    # Open SSE streams (every tab with Cecil open) would otherwise hold a
                    # graceful shutdown until systemd kills it 90 s later, on every deploy.
                    timeout_graceful_shutdown=8)
        return 0

    db.connect(s.db_path)

    if args.cmd == "create-owner":
        if db.query_one("SELECT id FROM users WHERE role = 'owner'"):
            print("An owner already exists.", file=sys.stderr)
            return 1
        pw = getpass.getpass("Password (min 10 chars): ")
        if pw != getpass.getpass("Repeat password: "):
            print("Passwords don't match.", file=sys.stderr)
            return 1
        try:
            uid = auth.create_user(args.email, pw, args.name, "owner", args.lang)
        except auth.AuthError as exc:
            print(exc, file=sys.stderr)
            return 1
        print(f"Owner created (id {uid}).")
        return 0

    owner = db.query_one("SELECT id FROM users WHERE role = 'owner' LIMIT 1")

    if args.cmd == "invite":
        token = auth.create_invite(owner["id"] if owner else None, "friend", args.note)
        print(web_link("invite", token))
        return 0

    if args.cmd == "reset-link":
        u = db.query_one("SELECT id FROM users WHERE email = ?", (args.email,))
        if not u:
            print("No such user.", file=sys.stderr)
            return 1
        print(web_link("reset", auth.create_reset(u["id"], owner["id"] if owner else u["id"])))
        return 0

    if args.cmd == "vapid-keys":
        from cecil import push

        public = push.write_keys_to_env(s.cecil_data_dir / ".env")
        print(f"VAPID keys are in {s.cecil_data_dir / '.env'} (public key {public[:12]}...).")
        return 0

    if args.cmd == "backfill-turns":
        from cecil import analytics

        print(f"backfilled {analytics.backfill_turns()} turns")
        return 0

    if args.cmd == "import-v1":
        from cecil import import_v1

        print(import_v1.run(args.file))
        return 0

    if args.cmd == "backup":
        return _backup(args.dest, args.keep_daily, args.keep_weekly)

    return 1


def _backup(dest: Path, keep_daily: int, keep_weekly: int) -> int:
    """Snapshot to DEST/daily/cecil-YYYYMMDD.sqlite3 (+ Sunday copies in weekly/), then prune."""
    from cecil import db

    now = datetime.now(UTC)
    daily = dest / "daily" / f"cecil-{now:%Y%m%d}.sqlite3"
    db.backup_to(daily)
    if now.weekday() == 6:
        weekly = dest / "weekly" / f"cecil-{now:%Y%m%d}.sqlite3"
        weekly.parent.mkdir(parents=True, exist_ok=True)
        weekly.write_bytes(daily.read_bytes())
    for folder, keep in ((dest / "daily", keep_daily), (dest / "weekly", keep_weekly)):
        if folder.exists():
            for old in sorted(folder.glob("cecil-*.sqlite3"))[:-keep]:
                old.unlink()
    print(f"Backup written: {daily}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
