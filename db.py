import sqlite3
import threading


class DB:
    def __init__(self, path: str):
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.Lock()
        with self.lock:
            self.conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS cache (
                    key TEXT PRIMARY KEY,
                    chat_id INTEGER NOT NULL,
                    msg_id INTEGER NOT NULL,
                    created TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY
                );
                CREATE TABLE IF NOT EXISTS stats (
                    user_id INTEGER PRIMARY KEY,
                    downloads INTEGER DEFAULT 0
                );
                """
            )
            self.conn.commit()

    # --- kesh ---
    def get_cache(self, key: str):
        with self.lock:
            row = self.conn.execute(
                "SELECT chat_id, msg_id FROM cache WHERE key=?", (key,)
            ).fetchone()
        return row

    def set_cache(self, key: str, chat_id: int, msg_id: int):
        with self.lock:
            self.conn.execute(
                "INSERT OR REPLACE INTO cache(key, chat_id, msg_id) VALUES (?,?,?)",
                (key, chat_id, msg_id),
            )
            self.conn.commit()

    def del_cache(self, key: str):
        with self.lock:
            self.conn.execute("DELETE FROM cache WHERE key=?", (key,))
            self.conn.commit()

    # --- ruxsat berilgan foydalanuvchilar ---
    def users(self) -> set[int]:
        with self.lock:
            return {r[0] for r in self.conn.execute("SELECT user_id FROM users")}

    def add_user(self, uid: int):
        with self.lock:
            self.conn.execute("INSERT OR IGNORE INTO users(user_id) VALUES (?)", (uid,))
            self.conn.commit()

    def remove_user(self, uid: int):
        with self.lock:
            self.conn.execute("DELETE FROM users WHERE user_id=?", (uid,))
            self.conn.commit()

    # --- statistika ---
    def inc(self, uid: int):
        with self.lock:
            self.conn.execute(
                "INSERT INTO stats(user_id, downloads) VALUES (?,1) "
                "ON CONFLICT(user_id) DO UPDATE SET downloads=downloads+1",
                (uid,),
            )
            self.conn.commit()

    def summary(self):
        with self.lock:
            users, total = self.conn.execute(
                "SELECT COUNT(*), COALESCE(SUM(downloads),0) FROM stats"
            ).fetchone()
            cached = self.conn.execute("SELECT COUNT(*) FROM cache").fetchone()[0]
        return users, total, cached
