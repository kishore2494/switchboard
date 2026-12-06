"""The audit ledger: one append-only row per decision and per call. The same rows answer
"what did you do for me yesterday?" (System Search) and "who approved this refund?" (an auditor)."""
from __future__ import annotations

from ..events import emit

import json
import sqlite3
import time
from pathlib import Path

from .. import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS ledger (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts REAL NOT NULL,
  thread_id TEXT NOT NULL,
  user_id TEXT NOT NULL,
  tool_id TEXT,
  tier TEXT,
  decision TEXT,          -- run | ask | block | approved | rejected | ok | error
  detail TEXT,            -- reasons, http status, error name
  args_json TEXT,
  idempotency_key TEXT,
  approved_by TEXT
);
CREATE INDEX IF NOT EXISTS ledger_thread ON ledger(thread_id);
CREATE INDEX IF NOT EXISTS ledger_user_ts ON ledger(user_id, ts);
"""


class Ledger:
    def __init__(self, path: Path | None = None):
        self.path = path or (config.VAR / "ledger.db")
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        self.db.executescript(SCHEMA)

    def write(self, thread_id: str, user_id: str, tool_id: str | None, tier: str | None, decision: str,
              detail: str = "", args: dict | None = None, idempotency_key: str | None = None, approved_by: str | None = None) -> None:
        self.db.execute("INSERT INTO ledger (ts, thread_id, user_id, tool_id, tier, decision, detail, args_json, idempotency_key, approved_by) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (time.time(), thread_id, user_id, tool_id, tier, decision, detail[:500],
                         json.dumps(args, default=str)[:4000] if args else None, idempotency_key, approved_by))
        self.db.commit()
        emit("ledger", "row", f"Logged \"{decision}\" for {tool_id or 'the request'}", thread_id=thread_id, user_id=user_id, tool=tool_id, tier=tier,
             decision=decision, detail=detail, idempotency_key=idempotency_key, approved_by=approved_by)

    def query(self, sql: str, params: tuple = ()) -> list[dict]:
        cur = self.db.execute(sql, params)
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]
