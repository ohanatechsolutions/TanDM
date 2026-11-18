"""REQ-014: online backups must be consistent, non-destructive and verifiable."""
import os
import sqlite3
import stat

import pytest

from tandm.app import Settings, connect, init_db
from tandm.backup import create_backup, verify_backup


def test_online_backup_has_data_and_integrity_and_is_private(tmp_path):
    active = tmp_path / "active.sqlite3"
    settings = Settings(DATABASE=str(active), ORG_SLUG="sample", ORG_NAME="Sample")
    init_db(settings)
    with connect(settings) as db:
        db.execute("INSERT INTO users(email,name) VALUES (?,?)", ("admin@example.org", "Admin"))
        db.commit()
    archive = tmp_path / "archive.sqlite3"
    assert create_backup(active, archive) == archive
    verify_backup(archive)
    with sqlite3.connect(archive) as db:
        assert db.execute("SELECT name FROM users WHERE email=?", ("admin@example.org",)).fetchone()[0] == "Admin"
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    if os.name == "posix":
        assert stat.S_IMODE(archive.stat().st_mode) == 0o600


def test_backup_refuses_overwrite_and_does_not_change_existing_file(tmp_path):
    settings = Settings(DATABASE=str(tmp_path / "live.sqlite3"))
    init_db(settings)
    dest = tmp_path / "copy.sqlite3"
    create_backup(settings.database, dest)
    original = dest.read_bytes()
    with pytest.raises(FileExistsError):
        create_backup(settings.database, dest)
    assert dest.read_bytes() == original


def test_backup_rejects_missing_and_non_tandm_database(tmp_path):
    with pytest.raises(ValueError):
        create_backup(tmp_path / "missing.sqlite3", tmp_path / "target.sqlite3")
    foreign = tmp_path / "foreign.sqlite3"
    with sqlite3.connect(foreign) as db:
        db.execute("CREATE TABLE examples (id INTEGER)")
    with pytest.raises(ValueError, match="not a recognized TanDM"):
        create_backup(foreign, tmp_path / "not_created.sqlite3")
    assert not (tmp_path / "not_created.sqlite3").exists()
    with pytest.raises(ValueError):
        verify_backup(foreign)


def test_backup_rejects_symlinks_and_missing_destination_folder(tmp_path):
    settings = Settings(DATABASE=str(tmp_path / "live.sqlite3"))
    init_db(settings)
    with pytest.raises(ValueError, match="directory"):
        create_backup(settings.database, tmp_path / "missing" / "copy.sqlite3")
    if hasattr(os, "symlink"):
        link = tmp_path / "source-link.sqlite3"
        try:
            link.symlink_to(settings.database)
        except OSError:
            pytest.skip("Symlinks not permitted in this environment")
        with pytest.raises(ValueError, match="regular SQLite"):
            create_backup(link, tmp_path / "copy.sqlite3")


def test_operator_cli_create_and_verify(tmp_path):
    import subprocess
    import sys

    settings = Settings(DATABASE=str(tmp_path / "cli-live.sqlite3"))
    init_db(settings)
    target = tmp_path / "cli-archive.sqlite3"
    create = subprocess.run(
        [sys.executable, "-m", "tandm.backup", "--source", str(settings.database), "--destination", str(target)],
        capture_output=True, text=True, check=False,
    )
    assert create.returncode == 0, create.stderr
    assert "created and verified" in create.stdout
    check = subprocess.run(
        [sys.executable, "-m", "tandm.backup", "--verify", str(target)],
        capture_output=True, text=True, check=False,
    )
    assert check.returncode == 0, check.stderr
    assert "verification OK" in check.stdout
    again = subprocess.run(
        [sys.executable, "-m", "tandm.backup", "--source", str(settings.database), "--destination", str(target)],
        capture_output=True, text=True, check=False,
    )
    assert again.returncode == 1
    assert "Refusing to overwrite" in again.stderr