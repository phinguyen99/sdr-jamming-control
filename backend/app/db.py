"""db.py - nhat ky lenh DIEU KHIEN (SQLite). Day la kenh dieu khien phat xa RF nen moi thao tac ghi deu duoc luu."""
from __future__ import annotations

import asyncio
import contextlib
import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import DATA_DIR

_SCHEMA = """
CREATE TABLE IF NOT EXISTS command_log (
  id      INTEGER PRIMARY KEY AUTOINCREMENT,
  ts      TEXT NOT NULL,
  user    TEXT,
  role    TEXT,
  command TEXT NOT NULL,
  params  TEXT,
  success INTEGER NOT NULL,
  detail  TEXT
);
CREATE INDEX IF NOT EXISTS idx_command_log_ts ON command_log(ts DESC);
"""


class CommandLog:
    def __init__(self, path: Path | None = None):
        self.path = path or (DATA_DIR / "jamming.db")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self._connect() as c:
            c.executescript(_SCHEMA)
            c.commit()

    def _connect(self):
        # closing(): 'with sqlite3.connect()' chi commit chu khong dong -> Windows giu khoa file
        return contextlib.closing(sqlite3.connect(self.path, timeout=5))

    def _add(self, user, role, command, params, success, detail) -> None:
        with self._lock, self._connect() as c:
            c.execute("INSERT INTO command_log(ts,user,role,command,params,success,detail) VALUES (?,?,?,?,?,?,?)",
                      (datetime.now(timezone.utc).isoformat(), user, role, command,
                       json.dumps(params, ensure_ascii=False), 1 if success else 0, detail))
            c.commit()

    def _recent(self, limit: int) -> list[dict[str, Any]]:
        with self._lock, self._connect() as c:
            c.row_factory = sqlite3.Row
            rows = c.execute("SELECT * FROM command_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [{**dict(r), "success": bool(r["success"]), "params": json.loads(r["params"] or "{}")} for r in rows]

    async def add(self, user: dict, command: str, params: dict, success: bool, detail: str = "") -> None:
        await asyncio.to_thread(self._add, user.get("username"), user.get("role"), command, params, success, detail)

    async def recent(self, limit: int = 100) -> list[dict[str, Any]]:
        return await asyncio.to_thread(self._recent, max(1, min(limit, 500)))
