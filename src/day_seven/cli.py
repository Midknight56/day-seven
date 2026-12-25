"""The `dayseven` command."""
from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from pathlib import Path

from pckit import clock, redact

from .ticker import Ticker
from . import agent_steps, calendar_file, retire, close, deals, drill, filing, receipts, revenue_ops, sheet, usage
from .context import Context, make_live
from .models import parse_month, prev_month

TENANCY = ("MULTI_TENANT", "SINGLE_TENANT")


def _source(args) -> object:
    kind = getattr(args, "source", "tenant")
    if kind == "costexplorer":
        return usage.CostExplorerCsv(args.usage, overhead_accounts=tuple(args.overhead_account or ()))
    return usage.TenantCsv(args.usage)


def _out(text: str = "") -> None:
    print(text)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="dayseven", description="Close the monthly AWS revenue split before AWS locks it on day 7.")
    p.add_argument("--data-dir", help="Where the database and files live (default .dayseven)")
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("init", help="Make the revenue attribution once")
    s.add_argument("--name", required=True)
    s.add_argument("--tenancy", choices=TENANCY, default="MULTI_TENANT")
    s.add_argument("--attribution", help="Use this existing revenue attribution id. Nothing is created.")
    s = sub.add_parser("build", help="Build the close sheet from a usage file")
    s.add_argument("month"); s.add_argument("--usage", required=True)
    s.add_argument("--source", choices=("tenant", "costexplorer"), default="tenant")
    s.add_argument("--overhead-account", action="append", help="An account whose use is shared overhead (repeatable)")
    s = sub.add_parser("check"); s.add_argument("month")
    s = sub.add_parser("send", help="Put a checked close in front of the approver"); s.add_argument("month")
    sh = sub.add_parser("sheet", help="Export or import the close sheet")
    sh.add_argument("action", choices=("export", "import")); sh.add_argument("month"); sh.add_argument("file")
    s = sub.add_parser("ask", help="Ask the AWS agent (35 seconds between messages)")
    s.add_argument("month"); s.add_argument("--step", choices=("ready", "crosscheck", "both"), default="both")
    s = sub.add_parser("draft", help="Ask the agent for a draft deal for a customer with usage and no deal (one agent message)")
    s.add_argument("month"); s.add_argument("account")
    s.add_argument("--industry", default="", help="The agent needs this for a new customer, e.g. Retail"); s.add_argument("--website", default="")
    s.add_argument("--country", default="", help="Two letter country code, e.g. US")
    s = sub.add_parser("drafts", help="List the draft requests of a month and what each waits for"); s.add_argument("month")
    s = sub.add_parser("decide", help="Approve, reject or change a draft the agent asked for. A named person decides.")
    s.add_argument("id"); s.add_argument("decision", choices=("approve", "reject", "change")); s.add_argument("--by", required=True)
    s.add_argument("--message", help="For a change: one line that says what to change")
    s = sub.add_parser("approve"); s.add_argument("month"); s.add_argument("--by", required=True); s.add_argument("--confirm", required=True)
    s = sub.add_parser("sendback"); s.add_argument("month"); s.add_argument("--by", required=True); s.add_argument("--note", required=True)
    s = sub.add_parser("file", help="File the approved close with AWS"); s.add_argument("month")
    sub.add_parser("status", help="Every month, its state and the hours to the lock")
    sub.add_parser("tick", help="Safe to run any number of times")
    s = sub.add_parser("calendar"); s.add_argument("--out", required=True); s.add_argument("--months", type=int, default=12)
    s = sub.add_parser("receipt"); s.add_argument("month")
    s = sub.add_parser("drill", help="Run the planted cases"); s.add_argument("--out", default="drill"); s.add_argument("--live", action="store_true")
    s = sub.add_parser("serve"); s.add_argument("--port", type=int, default=8766)
    s.add_argument("--demo", choices=("built", "empty", "day5", "cap", "filed", "sealed", "missed"), help="Serve invented data on the stand in, not your records")
    s.add_argument("--showcase", action="store_true", help="With --demo: leave the word (fictional) off the invented names")
    return p


def _demo_ctx(args) -> Context:
    import tempfile
    from datetime import datetime, timezone
    from . import demo
    root = Path(tempfile.mkdtemp(prefix="dayseven-demo-"))
    ctx = demo.build_world(root, demo.ManualClock(datetime(2026, 12, 3, 12, tzinfo=timezone.utc)), showcase=True if getattr(args, "showcase", False) else None)
    demo.seed_scenario(ctx, args.demo)
    return ctx


def run(args, ctx: Context) -> int:
    cmd = args.command
    if cmd == "init":
        made = revenue_ops.init(ctx, args.name, args.tenancy, attach=args.attribution)
        _out(f"Attribution {made['Id']} is ready.")
    elif cmd == "build":
        parse_month(args.month)
        built = close.build(ctx, args.month, _source(args))
        _out(f"Built {args.month}: {built['rows']} rows, total usage US${built['total']}.")
        for line in built["no_deal"]:
            _out(f"NO_DEAL: {line.customer_name or 'unknown'} used US${line.amount_usd} and has no deal. Not filed.")
        for deal in built["no_usage"]:
            _out(f"NO_USAGE: {deal.customer_name} ({deal.entity_id}) has a deal and no usage this month.")
    elif cmd == "check":
        found = close.check(ctx, args.month)
        for f in found:
            _out(f"{f.code}: {f.message}")
        _out("Checked. No blocking finding." if not found else f"{len(found)} finding(s). Approval stays off.")
        return 1 if found else 0
    elif cmd == "send":
        close.send(ctx, args.month)
        _out(f"{args.month} is waiting for approval.")
    elif cmd == "sheet":
        if args.action == "export":
            sheet.export(ctx.db, args.month, args.file)
            _out(f"Wrote {args.file}. It holds full account numbers: keep it on this PC.")
        else:
            changed = close.import_sheet(ctx, args.month, args.file)
            _out(f"Imported. {changed} share(s) changed by hand. Run: dayseven check {args.month}")
    elif cmd == "ask":
        if args.step in ("ready", "both"):
            _out(agent_steps.render_note(agent_steps.ready(ctx, args.month)))
        if args.step in ("crosscheck", "both"):
            _out(agent_steps.render_note(agent_steps.crosscheck(ctx, args.month)))
    elif cmd == "draft":
        for draft_id in agent_steps.ask_draft(ctx, args.month, args.account, args.industry, args.website, args.country):
            _show_draft(next(d for d in agent_steps.drafts(ctx, args.month) if d["id"] == draft_id))
        _out("Nothing is written until a named person decides: dayseven decide <id> approve|reject|change --by \"<name>\"")
    elif cmd == "drafts":
        for d in agent_steps.drafts(ctx, args.month):
            _show_draft(d)
        if not agent_steps.drafts(ctx, args.month):
            _out("No draft requests.")
    elif cmd == "decide":
        turn = agent_steps.decide_draft(ctx, args.id, args.decision, args.by, args.message)
        row = ctx.approvals.get(args.id)
        _out(f"Draft {args.id}: {agent_steps.SAID.get(row['state'], row['state'])} by {args.by}.")
        _out(agent_steps.labelled(turn.text))
    elif cmd == "approve":
        close.approve(ctx, args.month, args.by, args.confirm)
        _out(f"{args.month} approved by {args.by}.")
    elif cmd == "sendback":
        close.send_back(ctx, args.month, args.by, args.note)
        _out(f"{args.month} sent back.")
    elif cmd == "file":
        report = filing.file(ctx, args.month)
        _out(f"{args.month}: {report.state}. Filed {report.filed}, failed {report.failed}, missed {report.missed}.")
        return 0 if report.state == "filed" else 1
    elif cmd == "status":
        now = ctx.now()
        _out(f"{'Month':9} {'State':20} Hours to the lock")
        for c in ctx.db.closes():
            left = (clock.lock_time(*parse_month(c["month"])) - now).total_seconds() / 3600
            _out(f"{c['month']:9} {c['state']:20} {'locked' if left <= 0 else int(left)}")
        if not ctx.db.closes():
            _out("No close yet.")
    elif cmd == "tick":
        result = close.tick(ctx)
        for a in result.actions:
            _out(a)
        for alarm in result.alarms:
            _out(f"ALARM day {alarm.day}: {alarm.message}")
        if not result.actions and not result.alarms:
            _out("Nothing to do.")
    elif cmd == "calendar":
        from datetime import datetime, timezone
        calendar_file.write_ics(args.out, months=args.months, now=ctx.now() if ctx is not None else datetime.now(timezone.utc))   # it only reads the clock
        _out(f"Wrote {args.out}.")
    elif cmd == "receipt":
        _out(receipts.render_text(receipts.receipt(ctx.db, args.month, drafts=agent_steps.drafts(ctx, args.month))))
    elif cmd == "drill":
        if args.live:
            with retire.retiring(ctx):   # records made during the run are closed at the end
                summary = drill.run_live(ctx, args.out)
            _out(f"Ran {summary['ran']} of {summary['cases']} cases on the Sandbox ({summary['skipped']} skipped, each says why): "
                 f"{summary['matched']} matched our prediction, {summary['missed']} missed. "
                 f"Written to {Path(args.out) / 'results-live.json'}.")
            return 0
        summary = drill.run(args.out)
        _out(f"{summary['matched']} of {summary['cases']} cases matched our prediction, {summary['missed']} missed. "
             f"Run on the {summary['ran_on']}, not live. Written to {Path(args.out) / 'results.json'}.")
    elif cmd == "serve":
        import uvicorn
        from .web.app import create_app
        ticker = None if args.demo else Ticker(ctx, say=_out)      # a demo's clock stands still, so it never ticks
        if ticker:
            ticker.start()                                          # once now, then every hour
        try:
            uvicorn.run(create_app(ctx, port=args.port), host="127.0.0.1", port=args.port, log_level="warning")
        finally:
            if ticker:
                ticker.stop()
    return 0


def _show_draft(d: dict) -> None:
    """One draft request, field by field, under the label of the agent. Accounts are masked."""
    _out(f"Draft {d['id']}  {d['customer']}  {d['account']}  {d['said']}")
    _out(agent_steps.LABEL)
    for path, value in d["fields"]:
        _out(f"  {path}: {value}")


def main(argv: list[str] | None = None, ctx_factory: Callable[[argparse.Namespace], Context] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if (args.command == "drill" and not args.live) or (args.command == "calendar" and ctx_factory is None):
            return run(args, None)  # type: ignore[arg-type]   # these need no AWS key
        if args.command == "serve" and args.demo:
            ctx_factory = _demo_ctx
        ctx = ctx_factory(args) if ctx_factory else make_live(args.data_dir)
        return run(args, ctx)
    except (ValueError, RuntimeError, PermissionError, KeyError) as exc:  # NoLaunchedOpportunity is a RuntimeError
        print(f"Stopped: {redact.mask_text(str(exc))}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
