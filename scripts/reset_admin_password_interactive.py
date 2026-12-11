from __future__ import annotations

import getpass
import sqlite3
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from core_microgrid.db import password_hash, verify_password  # noqa: E402


def main() -> None:
    first = getpass.getpass("New coreadmin password: ")
    second = getpass.getpass("Repeat password: ")
    if first != second:
        raise SystemExit("Passwords did not match.")
    encoded = password_hash(first)
    db_path = ROOT / "runtime" / "app.db"
    connection = sqlite3.connect(db_path)
    try:
        with connection:
            row = connection.execute("SELECT id FROM users WHERE username='coreadmin'").fetchone()
            if not row:
                raise RuntimeError("coreadmin does not exist")
            connection.execute("UPDATE users SET password_hash=? WHERE id=?", (encoded, int(row[0])))
            connection.execute("DELETE FROM auth_sessions WHERE user_id=?", (int(row[0]),))
        stored = connection.execute("SELECT password_hash FROM users WHERE username='coreadmin'").fetchone()[0]
        if not verify_password(first, stored):
            raise RuntimeError("Post-update password verification failed")
    finally:
        connection.close()
    print("coreadmin password reset and verified; existing sessions revoked.")


if __name__ == "__main__":
    main()
