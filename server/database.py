import sqlite3
import threading
from contextlib import closing
from pathlib import Path


class Database:
    def __init__(self, path):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.initialize()

    def _connect(self):
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def initialize(self):
        with self._lock, closing(self._connect()) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    salt TEXT NOT NULL,
                    iterations INTEGER NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    failed_attempts INTEGER NOT NULL DEFAULT 0,
                    locked_until TEXT
                )
                """
            )
            connection.commit()

    def create_user(self, username, password_hash, salt, iterations):
        with self._lock, closing(self._connect()) as connection:
            try:
                connection.execute(
                    "INSERT INTO users (username, password_hash, salt, iterations) VALUES (?, ?, ?, ?)",
                    (username, password_hash, salt, iterations),
                )
                connection.commit()
                return True
            except sqlite3.IntegrityError:
                return False

    def get_user(self, username):
        with self._lock, closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM users WHERE username = ?", (username,)
            ).fetchone()
            return dict(row) if row else None

    def update_failed_attempts(self, username, attempts, locked_until=None):
        with self._lock, closing(self._connect()) as connection:
            connection.execute(
                "UPDATE users SET failed_attempts = ?, locked_until = ? WHERE username = ?",
                (attempts, locked_until, username),
            )
            connection.commit()

    def reset_failed_attempts(self, username):
        with self._lock, closing(self._connect()) as connection:
            connection.execute(
                "UPDATE users SET failed_attempts = 0, locked_until = NULL WHERE username = ?",
                (username,),
            )
            connection.commit()
