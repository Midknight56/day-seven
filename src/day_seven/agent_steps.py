"""Ask the AWS Partner Central agent for a second opinion. The agent never decides a row.

Our own row status comes from the API. The agent's text is only ever shown under a label.
"""
from __future__ import annotations

import calendar
import csv
import hashlib
import hmac
import io
import json
import secrets
import sqlite3
from decimal import Decimal

from pckit import documents, redact, selling

from .context import Context
from .models import ACCOUNT, parse_month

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


def draft_missing(ctx: Context, month: str, account: str, name: str, amount: Decimal, industry: str = "", website: str = "", country: str = "") -> list[str]:
    """Ask the agent for a draft opportunity for a customer that has usage and no deal.
    Nothing is created until a person approves. The request goes to the approval store."""
    year, mon = parse_month(month)
    after = (year + (mon // 12), mon % 12 + 1)                       # the month after the usage month
    close_date = f"{after[0]:04d}-{after[1]:02d}-{calendar.monthrange(*after)[1]:02d}"
    # The real agent first asked for a target close date and what the usage means (25 Dec 2026): the message answers both.
    text = (f"A customer named {name} (AWS account {account}) used US${amount:.2f} of our product in {month} and has no "
            f"opportunity. Create a draft opportunity for them. Do not submit it to AWS. Use only the facts in this message: "
            f"do not search the web and do not ask me to confirm details that you can leave empty. Target close date: {close_date}. "
            f"The US${amount:.2f} is usage that has already happened, not expected spend, so leave the spend fields empty.")
    # the agent needs these three facts for a new customer and only a person knows them
    facts = [f"{label}: {value.strip()}." for label, value in (("Industry", industry), ("Website", website), ("Country code", country.strip().upper())) if value.strip()]
    if facts:
        text += " " + " ".join(facts)
    turn = _send(ctx, month, "draft_missing", [{"type": "text", "text": text}])
    if not turn.approvals:
        return []
    return ctx.approvals.add(turn, APP, f"{month} {_mask(account)}",
                             {"customer": name, "account": _mask(account), "month": month, "usage_usd": f"{amount:.2f}"})


CHOICES = {"approve": "approve", "reject": "reject", "change": "override"}      # what the person says, and what the agent door calls it
SAID = {"pending": "waiting for a decision", "approved": "approved", "rejected": "rejected", "overridden": "changed", "expired": "expired"}


_SECRET = secrets.token_bytes(32)      # made when the app starts: a key is good for this run only


def customer_key(account: str) -> str:
    """A short key for a customer, so a page never has to carry a full account number. A plain hash of a 12 digit number can be
    found again by trying every number, so the key mixes in a secret that only this run knows."""
    return hmac.new(_SECRET, account.encode("utf-8"), hashlib.sha256).hexdigest()[:10]


def no_deal_lines(ctx: Context, month: str) -> list[dict]:
    """Usage lines of a customer that has no deal. The shared overhead is not a customer and is never listed."""
    have = {d.customer_account for d in ctx.db.deals()}
    waiting = {p["subject"] for p in ctx.approvals.pending(APP)}
    out = []
    for line in ctx.db.usage_rows(month):
        account = line["customer_account"]
        if account == "OVERHEAD" or account in have:
            continue
        out.append({"account": account, "name": line["customer_name"], "amount": Decimal(line["amount_usd"]), "masked": _mask(account),
                    "key": customer_key(account), "waiting": f"{month} {_mask(account)}" in waiting})
    return out


def open_deal_of(ctx: Context, name: str, account: str) -> tuple[str, str] | None:
    """A deal of this customer in any stage but Closed Lost: (id, stage), or None. The sheet only knows Launched and Committed deals, so a
    customer whose deal stands earlier (or whose draft of last month still waits) would look like a customer with no deal, and a second
    deal would be made. The deals of the customer's company name are read in every stage and each is compared by account number, or by
    company name when the record holds no account number."""
    for summary in selling.list_opportunities(ctx.settings, company_names=[name], client=ctx.selling):
        record = selling.get_opportunity(ctx.settings, summary["Id"], client=ctx.selling)
        stage = (record.get("LifeCycle") or {}).get("Stage", "")
        if stage == "Closed Lost":
            continue
        held = record.get("Customer", {}).get("Account", {})
        have = str(held.get("AwsAccountId") or "")
        same = have == account if have else str(held.get("CompanyName", "")).strip().lower() == name.strip().lower()
        if same:
            return record["Id"], stage
    return None


def ask_draft(ctx: Context, month: str, account: str, industry: str = "", website: str = "", country: str = "") -> list[str]:
    """Ask for a draft deal for one customer with no deal. One agent message. Returns the ids of the requests that wait for a person."""
    lines = {line["account"]: line for line in no_deal_lines(ctx, month)}
    if account not in lines:
        raise ValueError("That customer has a deal, or has no usage in this close, so there is nothing to draft.")
    if ctx.agent is None:
        raise ValueError("No agent is connected. Start with a key file to ask.")
    if lines[account]["waiting"]:
        raise ValueError("A draft for this customer waits for a decision. Decide it first.")
    line = lines[account]
    found = open_deal_of(ctx, line["name"], account)
    if found:     # no agent message is sent for a customer that already has a deal
        raise ValueError(f"{redact.mask_text(line['name'])} already has a deal: {found[0]}, stage {found[1]}. "
                         "A share needs a Launched or Committed deal. Move that one, or close it first.")
    ids = draft_missing(ctx, month, account, line["name"], line["amount"], industry, website, country)
    if not ids:
        said = ctx.db.notes(month)[-1]["text"] if ctx.db.notes(month) else ""
        raise ValueError("The agent did not ask to write anything. " + redact.mask_text(said)[:300])
    return ids


def decide_draft(ctx: Context, approval_id: str, decision: str, by: str, message: str | None = None):
    """A person's yes, no or change for a draft the agent proposed. A change needs its line of text."""
    if not by or not by.strip():
        raise ValueError("Say who decided. The name cannot be empty.")
    if decision not in CHOICES:
        raise ValueError("Choose approve, reject or change.")
    message = (message or "").strip() or None
    if decision == "change" and not message:
        raise ValueError("A change needs one line that says what to change.")
    row = ctx.approvals.get(approval_id)
    ctx.pacer.wait()
    turn = ctx.approvals.decide(ctx.agent, approval_id, CHOICES[decision], by.strip(), message)
    month = row["subject"].split(" ", 1)[0]
    if ctx.db.get_close(month) is not None:
        ctx.db.add_note(month, "draft", ctx.now().isoformat(), turn.session_id, turn.text)
    return turn


def _fields(parameters: dict, path: tuple = ()) -> list[tuple[str, str]]:
    """What the agent wants to write, field by field: the path of each value and the value, masked."""
    out: list[tuple[str, str]] = []
    if isinstance(parameters, dict):
        for key, value in parameters.items():
            out += _fields(value, path + (str(key),))
    elif isinstance(parameters, list):
        for i, value in enumerate(parameters, 1):
            out += _fields(value, path + (str(i),))
    else:
        out.append((" / ".join(path), redact.mask_text(str(parameters))))
    return out


PLAIN = {"CompanyName": "Company name", "Industry": "Industry", "WebsiteUrl": "Website", "AwsAccountId": "AWS account",
         "CountryCode": "Country code", "TargetCloseDate": "Target close date", "Stage": "Stage", "Title": "Deal title",
         "CustomerBusinessProblem": "Business problem", "NextSteps": "Next steps", "ExpectedCustomerSpend": "Expected spend"}


def plain_name(path: str) -> str:
    """A field path in words a partner manager reads. A path that is not known stays as the agent sent it, without "payload /"."""
    parts = path.split(" / ")
    if parts and parts[0] == "payload":
        parts = parts[1:]
    for i, part in enumerate(parts):
        if part in PLAIN:
            return " / ".join([PLAIN[part], *parts[i + 1:]])
    return " / ".join(parts)


def drafts(ctx: Context, month: str) -> list[dict]:
    """Every draft request of a month, whatever its state, for the page, the receipt and the command line."""
    db = sqlite3.connect(ctx.approvals.path)
    db.row_factory = sqlite3.Row
    try:
        rows = db.execute("SELECT * FROM approvals WHERE app=? AND subject LIKE ? ORDER BY created_utc, rowid", (APP, month + " %")).fetchall()
    finally:
        db.close()
    out = []
    for r in rows:
        summary = json.loads(r["summary_json"] or "{}")
        out.append({"id": r["id"], "state": r["state"], "said": SAID.get(r["state"], r["state"]), "customer": summary.get("customer", ""),
                    "account": summary.get("account", ""), "usage_usd": summary.get("usage_usd", ""), "tool": r["tool_name"] or "",
                    "fields": _fields(json.loads(r["parameters_json"] or "{}")), "created_utc": r["created_utc"] or "",
                    "decided_by": r["decided_by"] or "", "decided_utc": r["decided_utc"] or "", "message": redact.mask_text(r["message"] or "")})
        out[-1]["fields_plain"] = [(plain_name(path), value) for path, value in out[-1]["fields"]]    # for the page; the paths stay for the command line
    return out
