"""Explicit, non-destructive SQLite online backups for TanDM operators.

Backups exclude secrets from environment variables and do not restore or delete
application data. Run under the operating-system identity owning the service DB.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import os
import sqlite3
import stat
import tempfile
from pathlib import Path


def verify_backup(path: str | Path) -> None:
    """Reject a missing, corrupt, or structurally unrelated SQLite backup."""
    database = Path(path).expanduser().absolute()
    if not database.is_file() or database.is_symlink():
        raise ValueError("Backup must be an existing regular file, not a symbolic link")
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=10)) as db:
        check = db.execute("PRAGMA integrity_check").fetchone()
        if not check or check[0] != "ok":
            raise ValueError("SQLite backup failed integrity_check")
        required = {"organizations", "users", "memberships", "channels", "conversations", "messages"}
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not required.issubset(tables):
            raise ValueError("SQLite file is not a recognized TanDM database")


def create_backup(source: str | Path, destination: str | Path) -> Path:
    """Create verified backup without replacing any existing destination.

    Uses SQLite's online backup API to accommodate WAL and concurrent readers,
    and publishes with a hard-link that fails if the destination already exists.
    Backup output must be on a filesystem supporting hard links.
    """
    src = Path(source).expanduser().absolute()
    dest = Path(destination).expanduser().absolute()
    if not src.is_file() or src.is_symlink():
        raise ValueError("Source must be an existing regular SQLite file")
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(f"Refusing to overwrite backup destination: {dest}")
    if src == dest or src.resolve() == dest.resolve():
        raise ValueError("Backup destination must differ from the source database")
    if not dest.parent.is_dir():
        raise ValueError("Backup destination directory must already exist")
    if dest.parent.is_symlink():
        raise ValueError("Backup destination directory must not be a symbolic link")

    fd, tmp_name = tempfile.mkstemp(prefix=".tandm-backup-", suffix=".sqlite3", dir=dest.parent)
    tmp = Path(tmp_name)
    try:
        os.fchmod(fd, stat.S_IRUSR | stat.S_IWUSR) if hasattr(os, "fchmod") else None
        os.close(fd)
        fd = -1
        with closing(sqlite3.connect(src.as_uri() + "?mode=ro", uri=True, timeout=10)) as live:
            with closing(sqlite3.connect(tmp, timeout=10)) as backup:
                live.backup(backup, pages=256, sleep=0.1)
        verify_backup(tmp)
        # Exclusive publication: unlike os.replace, this never clobbers an existing backup.
        os.link(tmp, dest)
        return dest
    finally:
        if fd >= 0:
            os.close(fd)
        tmp.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Create or verify a TanDM SQLite backup (never restores or overwrites)")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--destination", help="New backup filename; existing files are never overwritten")
    group.add_argument("--verify", help="Check an existing TanDM backup without changing it")
    parser.add_argument("--source", default=os.environ.get("TANDM_DATABASE", "instance/tandm.sqlite3"),
                        help="Active TanDM DB path (default: TANDM_DATABASE or instance/tandm.sqlite3)")
    args = parser.parse_args()
    try:
        if args.verify:
            verify_backup(args.verify)
            print("Backup verification OK")
        else:
            result = create_backup(args.source, args.destination)
            print(f"Backup created and verified: {result}")
    except (ValueError, OSError, sqlite3.Error) as exc:
        parser.exit(status=1, message=f"Backup operation failed: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())