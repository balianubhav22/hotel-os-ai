"""Simple automated database backup utility for SQLite & PostgreSQL."""
from __future__ import annotations

import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from app.config import settings


def run_backup() -> Path:
    backup_dir = Path(settings.BACKUP_DIR)
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    if settings.is_sqlite:
        db_path = Path(settings.DATABASE_URL.replace("sqlite:///", ""))
        dest = backup_dir / f"hotel_os_{stamp}.db"
        shutil.copy2(db_path, dest)
        return dest
    dest = backup_dir / f"hotel_os_{stamp}.sql"
    with dest.open("w", encoding="utf-8") as fh:
        subprocess.run(["pg_dump", settings.DATABASE_URL], stdout=fh, check=True)
    return dest


if __name__ == "__main__":
    out = run_backup()
    print(f"Backup saved to {out}")
