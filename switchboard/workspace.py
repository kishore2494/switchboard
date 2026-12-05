"""Results live in a workspace, not in prompts.

Every API response becomes a DuckDB table (r1, r2, ...). The Orchestrator is shown the column
names, the row count and three sample rows, and asks questions in read-only SQL. Totals are
computed by the engine; a model never adds numbers. Large payloads never enter a prompt.
"""
from __future__ import annotations

import json
import re

import duckdb

from . import config

BLOCKED_SQL = re.compile(r"\b(insert|update|delete|drop|create|alter|attach|detach|copy|export|import|install|load|pragma|set|call|"
                         r"read_csv|read_json|read_parquet|read_text|read_blob|glob|httpfs|system|getenv)\b", re.I)


def _flatten(obj, prefix: str = "", out: dict | None = None) -> dict:
    out = {} if out is None else out
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "links":
                continue
            _flatten(v, f"{prefix}{k}_" if prefix or isinstance(v, dict) else f"{k}_", out) if isinstance(v, dict) \
                else _flatten(v, f"{prefix}{k}", out)
    elif isinstance(obj, list):
        if obj and all(isinstance(x, dict) for x in obj):
            # nested list of objects: keep the first object's scalar fields, store the rest as JSON
            out[prefix.rstrip("_") + "_json"] = json.dumps(obj)[:2000]
            for k, v in _flatten(obj[0]).items():
                out.setdefault(f"{prefix.rstrip('_')}_0_{k}", v)
        else:
            out[prefix.rstrip("_")] = json.dumps(obj)
    else:
        out[prefix.rstrip("_")] = obj
    return out


def _clean_name(name: str) -> str:
    """transaction_info_transaction_amount_value -> transaction_amount_value: drop wrapper prefixes."""
    for wrapper in ("transaction_info_", "payer_info_", "detail_", "invoice_"):
        if name.startswith(wrapper) and len(name) > len(wrapper) + 2:
            name = name[len(wrapper):]
    return re.sub(r"[^a-zA-Z0-9_]", "_", name)[:63]


def rows_of(payload) -> list[dict]:
    """Find the list of records in a response (items, transaction_details, ...) and flatten each."""
    if isinstance(payload, list):
        records = payload
    elif isinstance(payload, dict) and ("id" in payload or "dispute_id" in payload):
        records = [payload]                      # a single resource (an invoice, a dispute), not a collection
    elif isinstance(payload, dict):
        lists = [(k, v) for k, v in payload.items() if isinstance(v, list) and v and all(isinstance(x, dict) for x in v) and k != "links"]
        records = max(lists, key=lambda kv: len(kv[1]))[1] if lists else [payload]
    else:
        records = [{"value": payload}]
    rows = []
    for r in records:
        flat = _flatten(r)
        rows.append({_clean_name(k): v for k, v in flat.items()})
    return rows


class Workspace:
    def __init__(self, results: dict | None = None):
        self.con = duckdb.connect(":memory:")
        self.con.execute("SET enable_external_access = false")
        self.meta: dict[str, dict] = {}
        for name, payload in (results or {}).items():
            self._load(name, payload)

    def _load(self, name: str, payload) -> dict:
        rows = rows_of(payload)
        cols = sorted({k for r in rows for k in r})
        self.con.execute(f'CREATE OR REPLACE TABLE "{name}" ({", ".join(f"{c} VARCHAR" for c in cols) or "value VARCHAR"})')
        if rows and cols:
            self.con.executemany(f'INSERT INTO "{name}" VALUES ({", ".join("?" for _ in cols)})',
                                 [[None if r.get(c) is None else str(r.get(c)) for c in cols] for r in rows])
        # numeric-looking columns become DOUBLE so SUM/AVG work without casts
        for c in cols:
            vals = [r.get(c) for r in rows if r.get(c) not in (None, "")]
            if vals and all(re.fullmatch(r"-?\d+(\.\d+)?", str(v)) for v in vals) and not c.endswith(("_id", "id", "code", "number")):
                self.con.execute(f'ALTER TABLE "{name}" ALTER {c} TYPE DOUBLE')
        preview = self.con.execute(f'SELECT * FROM "{name}" LIMIT 3').fetchall()
        self.meta[name] = {"table": name, "rows": len(rows), "columns": cols[:40],
                           "preview": [dict(zip(cols, p)) for p in preview]}
        return self.meta[name]

    def add(self, name: str, payload) -> dict:
        return self._load(name, payload)

    def handle(self, name: str, max_cols: int = 18) -> str:
        """What a model is shown about a result: never the payload itself."""
        m = self.meta[name]
        prev = json.dumps(m["preview"][:2], default=str)[:500]
        return f"{name}: {m['rows']} rows; columns: {', '.join(m['columns'][:max_cols])}{' ...' if len(m['columns']) > max_cols else ''}; sample: {prev}"

    def query(self, sql: str, limit: int = 50) -> dict:
        sql = sql.strip().rstrip(";")
        if ";" in sql or not re.match(r"^\s*(select|with)\b", sql, re.I) or BLOCKED_SQL.search(sql):
            raise ValueError("only a single read-only SELECT is allowed")
        cur = self.con.execute(sql)
        cols = [d[0] for d in cur.description]
        rows = cur.fetchmany(limit)
        return {"columns": cols, "rows": [list(r) for r in rows], "row_count": len(rows)}

    def values(self) -> set[str]:
        """Structured values from results: valid sources for ids and amounts. Free-text fields are excluded,
        so an instruction hidden in an invoice note can never supply an id or an amount."""
        free = tuple(config.policy("limits")["free_text_fields"])
        out = set()
        for name, m in self.meta.items():
            for c in m["columns"]:
                if any(f in c.lower() for f in free) or c.endswith("_json"):
                    continue
                for (v,) in self.con.execute(f'SELECT DISTINCT CAST({c} AS VARCHAR) FROM "{name}" WHERE {c} IS NOT NULL LIMIT 500').fetchall():
                    out.add(str(v).strip().lower())
        return out

    def ref(self, expr: str):
        """ref(r1).id -> first row's id; ref(r1).items.dispute_id or ref(r1).dispute_id[] -> every row's value."""
        m = re.fullmatch(r"ref\((r\d+)\)\.?([\w.]*?)(\[\])?", expr.strip())
        if not m or m.group(1) not in self.meta:
            raise KeyError(f"unknown reference {expr}")
        name, field, many = m.group(1), (m.group(2) or "id").split(".")[-1], m.group(3)
        cols = self.meta[name]["columns"]
        col = field if field in cols else next((c for c in cols if c.endswith(field)), None)
        if col is None:
            raise KeyError(f"{name} has no column like '{field}'")
        vals = [r[0] for r in self.con.execute(f'SELECT {col} FROM "{name}"').fetchall()]
        return vals if (many or "items" in expr) else (vals[0] if vals else None)
