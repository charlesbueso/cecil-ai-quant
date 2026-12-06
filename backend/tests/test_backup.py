"""Nightly backup: encrypted with age when a recipient is set; never leaks finance data otherwise."""

import sqlite3
import tarfile
from contextlib import contextmanager

from cecil import backup, config, db, finance

RECIPIENT = "age1" + "q" * 58
SECRET = "CLIENTE-SECRETO-XYZ"


@contextmanager
def plain_writer(recipient, out):  # stands in for the age binary: same stream, no encryption
    assert recipient == RECIPIENT
    with open(out, "wb") as f:
        yield f


def owner_with_finance(make_user):
    uid = make_user("owner@test.io", "owner-password-1", "Carlos", role="owner")
    finance.add_fact(
        uid,
        {
            "label": SECRET,
            "amount": 215,
            "currency": "USD",
            "frequency": "monthly",
            "starts_on": None,
            "ends_on": None,
            "note": "",
        },
    )
    fdir = config.get_settings().cecil_data_dir / "finance"
    fdir.mkdir(exist_ok=True)
    (fdir / "doc.pdf").write_bytes(b"%PDF-1.4 statement")
    return uid


def test_encrypted_backup_holds_db_and_files(make_user, monkeypatch, tmp_path):
    owner_with_finance(make_user)
    monkeypatch.setattr(config.get_settings(), "backup_age_recipient", RECIPIENT)
    monkeypatch.setattr(backup, "_age_writer", plain_writer)
    dest = tmp_path / "bk"
    (dest / "daily").mkdir(parents=True)
    assert backup.run(dest, 30, 52) == 0
    files = sorted(p.name for p in (dest / "daily").iterdir())
    assert len(files) == 1 and files[0].endswith(".tar.age")  # no plain copy, no temp files
    with tarfile.open(dest / "daily" / files[0]) as tar:
        names = tar.getnames()
        assert "cecil.sqlite3" in names and "finance/doc.pdf" in names
        tar.extract("cecil.sqlite3", tmp_path / "out", filter="data")
    con = sqlite3.connect(tmp_path / "out" / "cecil.sqlite3")
    assert con.execute("SELECT label FROM fin_facts").fetchone()[0] == SECRET
    con.close()


def test_without_a_recipient_finance_is_left_out(make_user, tmp_path, capsys):
    owner_with_finance(make_user)
    dest = tmp_path / "bk"
    assert backup.run(dest, 30, 52) == 0
    (snap,) = (dest / "daily").glob("cecil-*.sqlite3")
    con = sqlite3.connect(snap)
    assert con.execute("SELECT COUNT(*) FROM fin_facts").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1  # the rest is intact
    con.close()
    assert SECRET.encode() not in snap.read_bytes()  # not even in free pages
    assert "unencrypted" in capsys.readouterr().err
    assert db.query_one("SELECT COUNT(*) n FROM fin_facts")["n"] == 1  # live data untouched


def test_bad_recipient_and_pruning(make_user, monkeypatch, tmp_path):
    monkeypatch.setattr(config.get_settings(), "backup_age_recipient", "not-a-key")
    assert backup.run(tmp_path / "bk", 30, 52) == 2
    monkeypatch.setattr(config.get_settings(), "backup_age_recipient", RECIPIENT)
    monkeypatch.setattr(backup, "_age_writer", plain_writer)
    daily = tmp_path / "bk" / "daily"
    daily.mkdir(parents=True)
    for d in ("20261101", "20261102", "20261103"):
        (daily / f"cecil-{d}.sqlite3").write_bytes(b"old")
    assert backup.run(tmp_path / "bk", 2, 52) == 0
    kept = sorted(p.name for p in daily.iterdir())
    assert len(kept) == 2 and kept[0] == "cecil-20261103.sqlite3" and kept[1].endswith(".tar.age")
