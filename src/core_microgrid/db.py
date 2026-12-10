from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path


PBKDF2_ITERATIONS = 600_000


def password_hash(password: str, salt: bytes | None = None) -> str:
    if len(password) < 14:
        raise ValueError("Password must contain at least 14 characters.")
    salt = salt or secrets.token_bytes(24)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algo, iterations, salt, expected = encoded.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations)).hex()
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


class Database:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, is_admin INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS auth_sessions(token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires_at TEXT NOT NULL, FOREIGN KEY(user_id) REFERENCES users(id));
            CREATE TABLE IF NOT EXISTS chats(id TEXT PRIMARY KEY, user_id INTEGER NOT NULL, title TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id TEXT NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL, created_at TEXT NOT NULL, FOREIGN KEY(chat_id) REFERENCES chats(id));
            CREATE TABLE IF NOT EXISTS uploads(id TEXT PRIMARY KEY, user_id INTEGER NOT NULL, filename TEXT NOT NULL, stored_path TEXT NOT NULL, profile_path TEXT NOT NULL, model_path TEXT NOT NULL, created_at TEXT NOT NULL);
            """)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def needs_setup(self) -> bool:
        with self.connect() as db:
            return db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0

    def bootstrap_admin(self, username: str, password: str) -> None:
        if not username or len(username) < 4:
            raise ValueError("Admin username must contain at least 4 characters.")
        with self.connect() as db:
            if db.execute("SELECT COUNT(*) FROM users").fetchone()[0]:
                raise RuntimeError("An administrator already exists; bootstrap is locked.")
            db.execute("INSERT INTO users(username,password_hash,created_at) VALUES(?,?,?)", (username, password_hash(password), datetime.now(timezone.utc).isoformat()))

    def login(self, username: str, password: str) -> str | None:
        with self.connect() as db:
            row = db.execute("SELECT id,password_hash FROM users WHERE username=?", (username,)).fetchone()
            if not row or not verify_password(password, row["password_hash"]):
                return None
            token = secrets.token_urlsafe(36)
            expires = datetime.now(timezone.utc) + timedelta(hours=24)
            db.execute("INSERT INTO auth_sessions(token_hash,user_id,expires_at) VALUES(?,?,?)", (hashlib.sha256(token.encode()).hexdigest(), row["id"], expires.isoformat()))
            return token

    def logout(self, token: str | None) -> None:
        if not token:
            return
        with self.connect() as db:
            db.execute("DELETE FROM auth_sessions WHERE token_hash=?", (hashlib.sha256(token.encode()).hexdigest(),))

    def user_from_session(self, token: str | None) -> int | None:
        if not token:
            return None
        now = datetime.now(timezone.utc).isoformat()
        with self.connect() as db:
            db.execute("DELETE FROM auth_sessions WHERE expires_at < ?", (now,))
            row = db.execute("SELECT user_id FROM auth_sessions WHERE token_hash=?", (hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
            return int(row[0]) if row else None

    def create_chat(self, user_id: int, title: str = "New microgrid analysis") -> str:
        import uuid
        chat_id, now = uuid.uuid4().hex, datetime.now(timezone.utc).isoformat()
        with self.connect() as db:
            db.execute("INSERT INTO chats(id,user_id,title,created_at,updated_at) VALUES(?,?,?,?,?)", (chat_id, user_id, title[:120], now, now))
        return chat_id

    def chats(self, user_id: int) -> list[dict]:
        with self.connect() as db:
            return [dict(r) for r in db.execute("SELECT id,title,created_at,updated_at FROM chats WHERE user_id=? ORDER BY updated_at DESC", (user_id,))]

    def delete_chat(self, user_id: int, chat_id: str) -> bool:
        with self.connect() as db:
            owned = db.execute("SELECT 1 FROM chats WHERE id=? AND user_id=?", (chat_id, user_id)).fetchone()
            if not owned:
                return False
            db.execute("DELETE FROM messages WHERE chat_id=?", (chat_id,))
            db.execute("DELETE FROM chats WHERE id=?", (chat_id,))
            return True

    def history(self, user_id: int, chat_id: str) -> list[dict[str, str]]:
        with self.connect() as db:
            owned = db.execute("SELECT 1 FROM chats WHERE id=? AND user_id=?", (chat_id, user_id)).fetchone()
            if not owned:
                raise PermissionError("Chat not found.")
            return [dict(r) for r in db.execute("SELECT role,content,created_at FROM messages WHERE chat_id=? ORDER BY id", (chat_id,))]

    def add_message(self, user_id: int, chat_id: str, role: str, content: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self.connect() as db:
            owned = db.execute("SELECT 1 FROM chats WHERE id=? AND user_id=?", (chat_id, user_id)).fetchone()
            if not owned:
                raise PermissionError("Chat not found.")
            db.execute("INSERT INTO messages(chat_id,role,content,created_at) VALUES(?,?,?,?)", (chat_id, role, content, now))
            db.execute("UPDATE chats SET updated_at=?, title=CASE WHEN title='New microgrid analysis' AND ?='user' THEN ? ELSE title END WHERE id=?", (now, role, content[:80], chat_id))

    def add_upload(self, upload_id: str, user_id: int, filename: str, stored_path: str, profile_path: str, model_path: str) -> None:
        with self.connect() as db:
            db.execute("INSERT INTO uploads VALUES(?,?,?,?,?,?,?)", (upload_id, user_id, filename, stored_path, profile_path, model_path, datetime.now(timezone.utc).isoformat()))

