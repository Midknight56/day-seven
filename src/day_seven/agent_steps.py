"""Ask the AWS Partner Central agent for a second opinion. The agent never decides a row.

Our own row status comes from the API. The agent's text is only ever shown under a label.
"""
from __future__ import annotations

import csv
import io
from decimal import Decimal

from pckit import documents, redact

from .context import Context
from .models import ACCOUNT

LABEL = "Written by the AWS agent. Check it."
APP = "day-seven"


def labelled(text: str) -> str:
    """The text as it is shown: masked, under the label. The raw text stays only in the local database."""
    return f"{LABEL}\n{redact.mask_text(text)}"


def render_note(note: dict) -> str:
    return labelled(note["text"])


def _send(ctx: Context, month: str, step: str, content: list[dict], session_id: str | None = None):
    ctx.pacer.wait()
    turn = ctx.agent.send_message(documents.limit(content), session_id=session_id, catalog=ctx.settings.catalog)
    ctx.db.add_note(month, step, ctx.now().isoformat(), turn.session_id, turn.text)
    return turn


def _note(ctx: Context, month: str) -> dict:
    return ctx.db.notes(month)[-1]


def ready(ctx: Context, month: str) -> dict:
    """One message: is this account ready for AWS Revenue Measurement, and what is missing."""
    text = ("Is this partner account ready for AWS Revenue Measurement? Say what is missing, if anything. "
            "Answer in plain text. Change nothing.")
    _send(ctx, month, "ready", [{"type": "text", "text": text}])
    return _note(ctx, month)


def _mask(account: str) -> str:
    return redact.mask_account(account) if ACCOUNT.fullmatch(account) else account


def agent_copy(ctx: Context, month: str) -> str:
    """The close as csv for the agent. Account numbers are masked: the agent does not need them."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["Deal id", "Customer", "AWS account", "Usage USD", "Share %"])
    for row in ctx.db.rows(month):
        writer.writerow([row.entity_id, row.customer_name, _mask(row.customer_account),
                         "" if row.usage_usd is None else format(row.usage_usd, "f"), row.percent_text])
    return buf.getvalue()


def crosscheck(ctx: Context, month: str) -> dict:
    """Send the close and ask for each deal's stage and customer. If the upload fails, the rows go as text."""
    csv_text = agent_copy(ctx, month)
    ask = ("Here is the revenue close for " + month + ". For each opportunity id in it, give its stage and the "
           "customer name. List launched opportunities that are not in it. Change nothing.")
    path = ctx.settings.data_dir / "agent" / f"close-{month}-agent-copy.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(csv_text, encoding="utf-8")
    try:
        account = ctx.sts.get_caller_identity()["Account"]
        uri = documents.upload(ctx.settings, path, client=ctx.s3, account=account)
        content = [{"type": "text", "text": ask}, documents.document_block(path.name, uri)]
    except Exception:
        content = [{"type": "text", "text": ask + "\n\n" + csv_text}]
    _send(ctx, month, "crosscheck", content)
    return _note(ctx, month)


def draft_missing(ctx: Context, month: str, account: str, name: str, amount: Decimal) -> list[str]:
    """Ask the agent for a draft opportunity for a customer that has usage and no deal.
    Nothing is created until a person approves. The request goes to the approval store."""
    text = (f"A customer named {name} (AWS account {account}) used US${amount:.2f} of our product in {month} and has no "
            "opportunity. Create a draft opportunity for them. Do not submit it to AWS.")
    turn = _send(ctx, month, "draft_missing", [{"type": "text", "text": text}])
    if not turn.approvals:
        return []
    return ctx.approvals.add(turn, APP, f"{month} {_mask(account)}",
                             {"customer": name, "account": _mask(account), "month": month, "usage_usd": f"{amount:.2f}"})


def decide_draft(ctx: Context, approval_id: str, decision: str, by: str, message: str | None = None):
    """A person's yes, no or change for a draft the agent proposed."""
    if not by or not by.strip():
        raise ValueError("Say who decided. The name cannot be empty.")
    ctx.pacer.wait()
    return ctx.approvals.decide(ctx.agent, approval_id, decision, by.strip(), message)
