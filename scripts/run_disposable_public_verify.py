from __future__ import annotations

import os
import secrets
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "dist" / "COREMicrogridAgent" / "runtime" / "app.db"
sys.path.insert(0, str(ROOT / "src"))

from core_microgrid.db import password_hash  # noqa: E402


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: run_disposable_public_verify.py https://host")
    username = "coretest_" + secrets.token_hex(5)
    password = "Temp!" + secrets.token_urlsafe(28)
    with sqlite3.connect(DB_PATH) as db:
        db.execute(
            "INSERT INTO users(username,password_hash,is_admin,created_at) VALUES(?,?,0,?)",
            (username, password_hash(password), datetime.now(timezone.utc).isoformat()),
        )
    env = os.environ.copy()
    env["CORE_VERIFY_USERNAME"] = username
    env["CORE_VERIFY_PASSWORD"] = password
    try:
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "verify_public.py"), sys.argv[1]],
            cwd=ROOT,
            env=env,
            text=True,
            capture_output=True,
            timeout=900,
        )
        print(result.stdout)
        if result.stderr:
            print(result.stderr, file=sys.stderr)
        raise SystemExit(result.returncode)
    finally:
        with sqlite3.connect(DB_PATH) as db:
            row = db.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()
            if row:
                user_id = row[0]
                chat_ids = [r[0] for r in db.execute("SELECT id FROM chats WHERE user_id=?", (user_id,))]
                for chat_id in chat_ids:
                    db.execute("DELETE FROM messages WHERE chat_id=?", (chat_id,))
                db.execute("DELETE FROM chats WHERE user_id=?", (user_id,))
                db.execute("DELETE FROM auth_sessions WHERE user_id=?", (user_id,))
                db.execute("DELETE FROM uploads WHERE user_id=?", (user_id,))
                db.execute("DELETE FROM users WHERE id=?", (user_id,))


if __name__ == "__main__":
    main()
