"""Nightly backup (`cecil backup DEST`).

With BACKUP_AGE_RECIPIENT set (an age public key, "age1..."), each snapshot is the database plus the owner's
finance files, packed in a tar and encrypted with age (https://age-encryption.org). The Zero only has the
public key: it can write backups but can never read them. The private key stays with the owner.

Restore (on any machine with age and the private key):
    age -d -i cecil-backup-key.txt cecil-YYYYMMDD.tar.age > cecil.tar
    tar xf cecil.tar            # -> cecil.sqlite3 and finance/
    then, with Cecil stopped, put both in ~/cecil-data and start it again.

Without a recipient the snapshot stays a plain SQLite file, but the finance tables are emptied first:
the owner's financial data never lands in a backup unencrypted.
"""

from __future__ import annotations

import os
import re
import shutil
import sqlite3
import subprocess  # noqa: S404 - runs the age binary with fixed arguments
import sys
import tarfile
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import IO

from cecil import db
from cecil.config import get_settings

RECIPIENT_RE = re.compile(r"^age1[02-9ac-hj-np-z]{58}$")


class BackupError(RuntimeError):
    pass


@contextmanager
def _age_writer(recipient: str, out: Path) -> Iterator[IO[bytes]]:
    """A stream whose bytes land in `out` encrypted to `recipient`."""
    exe = shutil.which("age")
    if not exe:
        raise BackupError("age is not installed (sudo apt install age)")
    with open(out, "wb") as f:
        proc = subprocess.Popen([exe, "-r", recipient], stdin=subprocess.PIPE, stdout=f)  # noqa: S603
        assert proc.stdin is not None  # noqa: S101 - PIPE was requested
        try:
            yield proc.stdin
        finally:
            proc.stdin.close()
            rc = proc.wait()
    if rc:
        raise BackupError(f"age exited with {rc}")


def _strip_finance(path: Path) -> None:
    """Empty every fin_* table in a snapshot and rewrite the file so no deleted page survives."""
    con = sqlite3.connect(path)
    try:
        con.execute("PRAGMA foreign_keys = OFF")
        con.execute("PRAGMA secure_delete = ON")
        names = [
            r[0]
            for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name LIKE 'fin\\_%' ESCAPE '\\'"
            )
        ]
        for n in names:
            con.execute(f'DELETE FROM "{n}"')
        con.commit()
        con.execute("VACUUM")
    finally:
        con.close()


def _finance_dir() -> Path:
    return get_settings().cecil_data_dir / "finance"


def run(dest: Path, keep_daily: int, keep_weekly: int) -> int:
    recipient = get_settings().backup_age_recipient.strip()
    if recipient and not RECIPIENT_RE.match(recipient):
        print("BACKUP_AGE_RECIPIENT is not an age public key (age1...)", file=sys.stderr)
        return 2
    now = datetime.now(UTC)
    stamp = f"{now:%Y%m%d}"
    daily_dir = dest / "daily"
    daily_dir.mkdir(parents=True, exist_ok=True)
    tmp = daily_dir / f".cecil-{stamp}.sqlite3.tmp"
    tmp.unlink(missing_ok=True)
    try:
        db.backup_to(tmp)
        if recipient:
            out = daily_dir / f"cecil-{stamp}.tar.age"
            partial = out.with_name(out.name + ".partial")
            with _age_writer(recipient, partial) as stream, tarfile.open(fileobj=stream, mode="w|") as tar:
                tar.add(tmp, arcname="cecil.sqlite3")
                fin = _finance_dir()
                if fin.exists():
                    tar.add(fin, arcname="finance")
            os.replace(partial, out)
            # An unencrypted copy from earlier today is superseded by this one.
            (daily_dir / f"cecil-{stamp}.sqlite3").unlink(missing_ok=True)
        else:
            _strip_finance(tmp)
            out = daily_dir / f"cecil-{stamp}.sqlite3"
            os.replace(tmp, out)
            print(
                "WARNING: BACKUP_AGE_RECIPIENT is not set: this snapshot is unencrypted and leaves out "
                "Mis finanzas.",
                file=sys.stderr,
            )
    except (BackupError, OSError, sqlite3.Error, tarfile.TarError) as exc:
        print(f"Backup failed: {exc}", file=sys.stderr)
        for leftover in daily_dir.glob(".cecil-*.tmp"):
            leftover.unlink(missing_ok=True)
        for leftover in daily_dir.glob("*.partial"):
            leftover.unlink(missing_ok=True)
        return 1
    finally:
        tmp.unlink(missing_ok=True)
    os.chmod(out, 0o600)
    if now.weekday() == 6:
        weekly = dest / "weekly" / out.name
        weekly.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(out, weekly)
        os.chmod(weekly, 0o600)
    for folder, keep in ((daily_dir, keep_daily), (dest / "weekly", keep_weekly)):
        if folder.exists():
            snaps = sorted(p for p in folder.glob("cecil-*") if p.suffix in (".sqlite3", ".age"))
            for old in snaps[:-keep]:
                old.unlink()
    print(f"Backup written: {out}")
    return 0
