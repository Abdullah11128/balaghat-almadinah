"""ذاكرة مؤقتة للردود الصحيحة وعدّاد يومي للطلبات الفعلية (SQLite)."""
from __future__ import annotations

import sqlite3
import threading
import time
from collections.abc import Callable
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


class ResponseCache:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db:
            db.execute("CREATE TABLE IF NOT EXISTS responses (key TEXT PRIMARY KEY, task TEXT, model TEXT, "
                       "created_at TEXT, body TEXT, prompt_tokens INTEGER, output_tokens INTEGER)")
            db.execute("CREATE TABLE IF NOT EXISTS usage (day TEXT PRIMARY KEY, requests INTEGER, "
                       "prompt_tokens INTEGER, output_tokens INTEGER)")

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.path, timeout=15)
        try:
            with db:
                yield db
        finally:
            db.close()   # ضروري على Windows حتى لا يبقى الملف مقفلًا

    @staticmethod
    def _day() -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    def get(self, key: str) -> str | None:
        with self._db() as db:
            row = db.execute("SELECT body FROM responses WHERE key=?", (key,)).fetchone()
        return row[0] if row else None

    def put(self, key: str, task: str, model: str, body: str, prompt_tokens: int, output_tokens: int) -> None:
        with self._db() as db:
            db.execute("INSERT OR REPLACE INTO responses VALUES (?,?,?,?,?,?,?)",
                       (key, task, model, datetime.now(timezone.utc).isoformat(timespec="seconds"), body,
                        prompt_tokens, output_tokens))

    def delete(self, key: str) -> None:
        with self._db() as db:
            db.execute("DELETE FROM responses WHERE key=?", (key,))

    def reserve_request(self, limit: int) -> bool:
        """يحجز طلبًا من حد اليوم. يعيد False إذا بلغ الحد."""
        day = self._day()
        with self._db() as db:
            db.execute("INSERT OR IGNORE INTO usage VALUES (?,0,0,0)", (day,))
            cur = db.execute("UPDATE usage SET requests = requests + 1 WHERE day=? AND requests < ?", (day, limit))
            return cur.rowcount == 1

    def add_tokens(self, prompt_tokens: int, output_tokens: int) -> None:
        with self._db() as db:
            db.execute("UPDATE usage SET prompt_tokens = prompt_tokens + ?, output_tokens = output_tokens + ? WHERE day=?",
                       (prompt_tokens, output_tokens, self._day()))

    def usage_today(self) -> dict:
        with self._db() as db:
            row = db.execute("SELECT requests, prompt_tokens, output_tokens FROM usage WHERE day=?", (self._day(),)).fetchone()
            n = db.execute("SELECT COUNT(*) FROM responses").fetchone()[0]
        r = row or (0, 0, 0)
        return {"requests": r[0], "prompt_tokens": r[1], "output_tokens": r[2], "cached_responses": n}


class MinuteLimiter:
    """نافذة منزلقة: لا يتجاوز عدد الطلبات حد الدقيقة حتى مع عدة مستخدمين."""

    def __init__(self, per_minute: int, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep):
        self.per_minute, self._clock, self._sleep = per_minute, clock, sleep
        self._times: list[float] = []
        self._lock = threading.Lock()

    def acquire(self, max_wait: float) -> bool:
        waited = 0.0
        while True:
            with self._lock:
                now = self._clock()
                self._times = [t for t in self._times if now - t < 60]
                if len(self._times) < self.per_minute:
                    self._times.append(now)
                    return True
                wait = 60 - (now - self._times[0]) + 0.05
            if waited + wait > max_wait:
                return False
            self._sleep(wait)
            waited += wait
