from __future__ import annotations

import getpass
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from core_microgrid.db import password_hash, verify_password  # noqa: E402


def main() -> None:
    password = getpass.getpass("Password for packaged coreadmin: ")
    repeated = getpass.getpass("Repeat password: ")
    if password != repeated:
        raise SystemExit("Passwords did not match.")
    encoded = password_hash(password)
    db_path = ROOT / "dist" / "COREMicrogridAgent" / "runtime" / "app.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path)
    try:
        with connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, is_admin INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS auth_sessions(token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires_at TEXT NOT NULL);
            """)
            row = connection.execute("SELECT id FROM users WHERE username='coreadmin'").fetchone()
            if row:
                connection.execute("UPDATE users SET password_hash=? WHERE id=?", (encoded, int(row[0])))
                connection.execute("DELETE FROM auth_sessions WHERE user_id=?", (int(row[0]),))
            else:
                connection.execute("INSERT INTO users(username,password_hash,created_at) VALUES(?,?,?)", ("coreadmin", encoded, datetime.now(timezone.utc).isoformat()))
        stored = connection.execute("SELECT password_hash FROM users WHERE username='coreadmin'").fetchone()[0]
        if not verify_password(password, stored):
            raise RuntimeError("Packaged admin verification failed")
    finally:
        connection.close()
    print("Packaged coreadmin provisioned and verified; setup race is closed.")


if __name__ == "__main__":
    main()
