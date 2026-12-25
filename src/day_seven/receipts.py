"""The receipt of a close: what was filed, who approved it, and how long before the lock."""
from __future__ import annotations

from datetime import datetime

from pckit import redact

from .db import Db
from .models import ACCOUNT, parse_month

WIDE = 12


def _mask(account: str) -> str:
    return redact.mask_account(account) if ACCOUNT.fullmatch(account) else account


def receipt(db: Db, month: str, drafts: list[dict] | None = None) -> dict:
    parse_month(month)
    close = db.get_close(month) or {}
    filed = close.get("filed_utc")
    lock = close.get("lock_utc")
    margin = None
    if filed and lock:
        margin = int((datetime.fromisoformat(lock) - datetime.fromisoformat(filed)).total_seconds() // 3600)
    evidence: dict[tuple[str, str], int] = {}
    for u in db.usage_rows(month):
        evidence[(u["evidence_path"], u["evidence_sha256"])] = evidence.get((u["evidence_path"], u["evidence_sha256"]), 0) + 1
    return {
        "month": month, "state": close.get("state", "not built"), "attribution_id": db.get_setting("attribution_id") or "",
        "attribution_name": db.get_setting("attribution_name") or "",
        "revision_before": close.get("revision_before") or "", "revision_after": close.get("revision_after") or "",
        "approver": close.get("approved_by") or "", "approved_utc": close.get("approved_utc") or "",
        "filed_utc": filed or "", "lock_utc": lock or "", "margin_hours": margin,
        "total_usage_usd": close.get("total_usage_usd") or "",
        "drafts": drafts or [],
        "task_ids": [t["task_id"] for t in db.tasks(month)],
        "evidence": [{"file": f, "sha256": h, "rows": n} for (f, h), n in evidence.items()],
        "rows": [{"deal_id": r.entity_id, "customer": r.customer_name, "account": _mask(r.customer_account),
                  "percent": r.percent_text, "last_month": "" if r.prev_percent is None else format(r.prev_percent, "f"),
                  "action": r.action, "verdict": r.status, "error": r.error_code, "allocation_id": r.allocation_id,
                  "manual": r.manual, "note": r.manual_note}
                 for r in db.rows(month)],
    }


def render_text(data: dict) -> str:
    out = [f"Receipt for {data['month']}", f"State: {data['state']}",
           f"Attribution: {data['attribution_id']} {data['attribution_name']}".strip()]
    if data["margin_hours"] is None:
        out.append("This month is not filed yet.")
    else:
        out.append(f"Filed {data['margin_hours']} hours before the lock.")
    out += [f"Approved by {data['approver'] or 'nobody yet'} at {data['approved_utc'] or 'no time'}",
            f"Revision {data['revision_before']} to {data['revision_after']}", f"Lock: {data['lock_utc']}"]
    for row in data["rows"]:
        out.append(f"{row['deal_id']}  {row['account']}  {row['percent']}%  {row['verdict']}")
    for task in data["task_ids"]:
        out.append(f"Task {task}")
    for ev in data["evidence"]:
        out.append(f"Evidence {ev['file']}  SHA-256 {ev['sha256']}")
    for d in data.get("drafts") or []:
        who = f" by {d['decided_by']} at {d['decided_utc']}" if d["decided_by"] else ""
        out.append(f"Draft deal for {d['customer']} {d['account']}: {d['said']}{who}")
    return "\n".join(out)
