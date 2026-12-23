"""SQLite store. Money and percents are Decimal, kept as text."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable

from .models import Deal, Finding, RowDraft, UsageLine

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS deals(entity_type TEXT, entity_id TEXT, customer_name TEXT, customer_account TEXT,
  stage TEXT, PRIMARY KEY(entity_type, entity_id));
CREATE TABLE IF NOT EXISTS usage(month TEXT, customer_account TEXT, customer_name TEXT, amount_usd TEXT,
  source TEXT, evidence_path TEXT, evidence_sha256 TEXT);
CREATE TABLE IF NOT EXISTS closes(month TEXT PRIMARY KEY, state TEXT, total_usage_usd TEXT, revision_at_build TEXT,
  built_utc TEXT, approved_by TEXT, approved_utc TEXT, filed_utc TEXT, lock_utc TEXT, note TEXT,
  revision_before TEXT, revision_after TEXT);
CREATE TABLE IF NOT EXISTS rows(month TEXT, entity_type TEXT, entity_id TEXT, customer_account TEXT,
  usage_usd TEXT, percent TEXT, prev_percent TEXT, manual INTEGER, manual_note TEXT, action TEXT,
  allocation_id TEXT, status TEXT, error_code TEXT, error_message TEXT,
  customer_name TEXT, stage TEXT, needs_split INTEGER, inactivate INTEGER,
  PRIMARY KEY(month, entity_type, entity_id, customer_account));
CREATE TABLE IF NOT EXISTS tasks(task_id TEXT PRIMARY KEY, month TEXT, batch INTEGER, started_utc TEXT,
  ended_utc TEXT, status TEXT, raw_json TEXT);
CREATE TABLE IF NOT EXISTS agent_notes(month TEXT, step TEXT, utc TEXT, session_id TEXT, text TEXT);
CREATE TABLE IF NOT EXISTS findings(month TEXT, code TEXT, entity_id TEXT, customer_account TEXT, message TEXT,
  blocking INTEGER);
"""


def _d(value: Decimal | None) -> str | None:
    return None if value is None else str(value)


def _dec(value: str | None) -> Decimal | None:
    return None if value in (None, "") else Decimal(value)


class Db:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._tx() as conn:
            conn.executescript(SCHEMA)

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn

    @contextmanager
    def _tx(self):
        """One transaction. The connection is closed at the end, so Windows lets go of the file."""
        conn = self._conn()
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _all(self, sql: str, *args: Any) -> list[dict]:
        conn = self._conn()
        try:
            return [dict(r) for r in conn.execute(sql, args).fetchall()]
        finally:
            conn.close()

    def _run(self, sql: str, *args: Any) -> None:
        with self._tx() as conn:
            conn.execute(sql, args)

    # settings
    def get_setting(self, key: str, default: str | None = None) -> str | None:
        found = self._all("SELECT value FROM settings WHERE key=?", key)
        return found[0]["value"] if found else default

    def set_setting(self, key: str, value: str) -> None:
        self._run("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", key, value)

    # deals
    def replace_deals(self, deals: Iterable[Deal]) -> None:
        with self._tx() as conn:
            conn.execute("DELETE FROM deals")
            conn.executemany("INSERT INTO deals VALUES(?,?,?,?,?)",
                             [(d.entity_type, d.entity_id, d.customer_name, d.customer_account, d.stage) for d in deals])

    def deals(self) -> list[Deal]:
        return [Deal(**r) for r in self._all("SELECT * FROM deals ORDER BY entity_id")]

    # usage
    def replace_usage(self, month: str, lines: Iterable[UsageLine], source: str, path: str, digest: str) -> None:
        with self._tx() as conn:
            conn.execute("DELETE FROM usage WHERE month=?", (month,))
            conn.executemany("INSERT INTO usage VALUES(?,?,?,?,?,?,?)",
                             [(l.month, l.customer_account, l.customer_name, str(l.amount_usd), source, path, digest)
                              for l in lines])

    def usage_rows(self, month: str) -> list[dict]:
        return self._all("SELECT * FROM usage WHERE month=? ORDER BY customer_account", month)

    # closes
    def get_close(self, month: str) -> dict | None:
        found = self._all("SELECT * FROM closes WHERE month=?", month)
        return found[0] if found else None

    def upsert_close(self, month: str, **fields: Any) -> None:
        if self.get_close(month) is None:
            self._run("INSERT INTO closes(month, state) VALUES(?,?)", month, fields.pop("state", "open"))
        for name, value in fields.items():
            self._run(f"UPDATE closes SET {name}=? WHERE month=?", value, month)

    def closes(self) -> list[dict]:
        return self._all("SELECT * FROM closes ORDER BY month")

    # rows
    def replace_rows(self, month: str, rows: Iterable[RowDraft]) -> None:
        with self._tx() as conn:
            conn.execute("DELETE FROM rows WHERE month=?", (month,))
            for r in rows:
                conn.execute("INSERT INTO rows VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                             (month, r.entity_type, r.entity_id, r.customer_account, _d(r.usage_usd), _d(r.percent),
                              _d(r.prev_percent), int(r.manual), r.manual_note, r.action, r.allocation_id, r.status,
                              r.error_code, r.error_message, r.customer_name, r.stage, int(r.needs_split),
                              int(r.inactivate)))

    def rows(self, month: str) -> list[RowDraft]:
        out = []
        for r in self._all("SELECT * FROM rows WHERE month=? ORDER BY entity_id, customer_account", month):
            out.append(RowDraft(month=month, entity_type=r["entity_type"], entity_id=r["entity_id"],
                                customer_account=r["customer_account"], customer_name=r["customer_name"] or "",
                                usage_usd=_dec(r["usage_usd"]), percent=_dec(r["percent"]),
                                prev_percent=_dec(r["prev_percent"]), manual=bool(r["manual"]),
                                manual_note=r["manual_note"] or "", action=r["action"], allocation_id=r["allocation_id"] or "",
                                status=r["status"], error_code=r["error_code"] or "",
                                error_message=r["error_message"] or "", stage=r["stage"] or "",
                                needs_split=bool(r["needs_split"]), inactivate=bool(r["inactivate"])))
        return out

    def update_row(self, month: str, key: tuple[str, str, str], **fields: Any) -> None:
        for name, value in fields.items():
            self._run(f"UPDATE rows SET {name}=? WHERE month=? AND entity_type=? AND entity_id=? AND customer_account=?",
                      value, month, *key)

    # tasks, notes, findings
    def add_task(self, task_id: str, month: str, batch: int, started: str, ended: str, status: str, raw: str) -> None:
        self._run("INSERT OR REPLACE INTO tasks VALUES(?,?,?,?,?,?,?)", task_id, month, batch, started, ended, status, raw)

    def tasks(self, month: str) -> list[dict]:
        return self._all("SELECT * FROM tasks WHERE month=? ORDER BY started_utc, batch", month)

    def add_note(self, month: str, step: str, utc: str, session_id: str | None, text: str) -> None:
        self._run("INSERT INTO agent_notes VALUES(?,?,?,?,?)", month, step, utc, session_id or "", text)

    def notes(self, month: str) -> list[dict]:
        return self._all("SELECT * FROM agent_notes WHERE month=? ORDER BY rowid", month)

    def replace_findings(self, month: str, findings: Iterable[Finding]) -> None:
        with self._tx() as conn:
            conn.execute("DELETE FROM findings WHERE month=?", (month,))
            conn.executemany("INSERT INTO findings VALUES(?,?,?,?,?,?)",
                             [(month, f.code, f.entity_id, f.customer_account, f.message, int(f.blocking)) for f in findings])

    def findings(self, month: str) -> list[Finding]:
        return [Finding(code=r["code"], message=r["message"], entity_id=r["entity_id"] or "",
                        customer_account=r["customer_account"] or "", blocking=bool(r["blocking"]))
                for r in self._all("SELECT * FROM findings WHERE month=? ORDER BY rowid", month)]
