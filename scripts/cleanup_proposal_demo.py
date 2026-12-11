from __future__ import annotations

import sqlite3
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "runtime" / "app.db"
USERNAME = "proposal_demo"


def main() -> None:
    if not DB.exists():
        print("No runtime database; nothing to clean.")
        return
    connection = sqlite3.connect(DB)
    try:
        row = connection.execute("SELECT id FROM users WHERE username=?", (USERNAME,)).fetchone()
        if not row:
            print("Disposable proposal account already absent.")
            return
        user_id = int(row[0])
        chat_ids = [r[0] for r in connection.execute("SELECT id FROM chats WHERE user_id=?", (user_id,))]
        with connection:
            for chat_id in chat_ids:
                connection.execute("DELETE FROM messages WHERE chat_id=?", (chat_id,))
            connection.execute("DELETE FROM chats WHERE user_id=?", (user_id,))
            connection.execute("DELETE FROM uploads WHERE user_id=?", (user_id,))
            connection.execute("DELETE FROM auth_sessions WHERE user_id=?", (user_id,))
            connection.execute("DELETE FROM users WHERE id=?", (user_id,))
        remaining = [r[0] for r in connection.execute("SELECT username FROM users ORDER BY username")]
        print(f"Removed disposable account {USERNAME!r}; remaining users: {remaining}")
    finally:
        connection.close()


if __name__ == "__main__":
    main()
