"""State persistence: Postgres app_state table, in-memory fallback.

Set DATABASE_URL (compose does) for durability across API restarts;
without it, state lives in process memory (tests/local dev).
"""

from __future__ import annotations

import json
import os


class Store:
    def __init__(self) -> None:
        self._memory: dict[str, dict] = {}
        self._dsn = os.environ.get("DATABASE_URL")

    def _conn(self):
        import psycopg

        return psycopg.connect(self._dsn)

    def load(self, key: str) -> dict:
        if not self._dsn:
            return self._memory.get(key, {})
        try:
            with self._conn() as conn, conn.cursor() as cur:
                cur.execute(
                    "CREATE TABLE IF NOT EXISTS app_state ("
                    "key TEXT PRIMARY KEY, value JSONB NOT NULL, "
                    "updated_at TIMESTAMPTZ NOT NULL DEFAULT now())"
                )
                cur.execute("SELECT value FROM app_state WHERE key = %s", (key,))
                row = cur.fetchone()
                conn.commit()
                return row[0] if row else {}
        except Exception:
            return self._memory.get(key, {})

    def save(self, key: str, value: dict) -> None:
        self._memory[key] = value
        if not self._dsn:
            return
        try:
            with self._conn() as conn, conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO app_state (key, value) VALUES (%s, %s) "
                    "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, "
                    "updated_at = now()",
                    (key, json.dumps(value)),
                )
                conn.commit()
        except Exception:
            pass  # memory copy remains authoritative until DB returns
