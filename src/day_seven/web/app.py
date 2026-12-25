"""The Day Seven pages. Binds to 127.0.0.1 only. Same origin only for every POST."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pckit import clock, redact
from pckit.errors import PcError

from .. import close as close_mod
from .. import agent_steps, filing, precheck, receipts, shares, usage as usage_mod
from ..context import Context
from .markup import render as render_agent
from ..models import ACCOUNT, CREATE, MONTH, NONE, prev_month, parse_month

MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]

HERE = Path(__file__).resolve().parent
LABELS = {"open": "Not started", "sheet_built": "Sheet built", "checked": "Checked", "awaiting_approval": "Waiting for approval",
          "approved": "Approved", "filing": "Filing", "needs_repair": "Needs repair", "filed": "Filed", "sealed": "Sealed",
          "missed": "Missed", "not built": "Not built"}
TONES = {"filed": "good", "sealed": "good", "missed": "bad", "needs_repair": "bad"}
DRILL_RESULTS = Path(__file__).resolve().parents[3] / "drill" / "results.json"


def mask(value: str) -> str:
    return redact.mask_account(value) if ACCOUNT.fullmatch(value or "") else value


def lock_info(month: str, now: datetime) -> dict:
    """The seven boxes for the close of `month`: days 1 to 7 of the next month, in UTC."""
    year, mon = parse_month(month)
    lock = clock.lock_time(year, mon)
    start = lock.replace(day=1)
    boxes, done = [], 0
    for n in range(1, 8):
        day_start = start + timedelta(days=n - 1)
        if now >= day_start + timedelta(days=1):
            state, done = "done", done + 1
        elif now >= day_start:
            state = "today"
        else:
            state = "empty"
        boxes.append({"n": n, "state": state})
    progress = min(1.0, max(0.0, (now - start).total_seconds() / (lock - start).total_seconds()))
    left = (lock - now).total_seconds()
    if left <= 0:
        text = f"Locked. AWS stopped taking changes for {month}."
    else:
        hours = int(-(-left // 3600))
        days = left / 86400
        text = f"{hours} hour{'s' if hours != 1 else ''} to the lock ({int(-(-days // 1))} day{'s' if int(-(-days // 1)) != 1 else ''} left)"
    return {"boxes": boxes, "done": done, "text": text, "locked": left <= 0, "hours": max(0, int(-(-left // 3600))),
            "progress": progress, "percent": f"{progress * 100:.2f}"}


def change_text(row) -> str:
    if row.action == NONE:
        return "No change"
    if row.inactivate:
        return "Set inactive"
    return "New" if row.action == CREATE else "Change"


def money(value) -> str:
    """12840.55 -> 12,840.55. Empty stays empty."""
    if value is None or value == "":
        return ""
    return f"{Decimal(str(value)):,.2f}"


def month_name(month: str) -> str:
    year, mon = parse_month(month)
    return f"{MONTH_NAMES[mon - 1]} {year}"


def seal_for(state: str, locked: bool) -> dict:
    """The words on the wax seal. They say only what is true for the state: nothing is SEALED before the lock."""
    if state == "sealed":
        return {"kind": "sealed", "small": "DAY 7 LOCK", "main": "SEALED"}
    if state == "missed":
        return {"kind": "missed", "small": "DAY 7 LOCK", "main": "MISSED"}
    if state == "filed":
        return {"kind": "filed", "small": "ALL SHARES", "main": "FILED"}
    if locked:
        return {"kind": "locked", "small": "DAY 7", "main": "LOCKED"}
    return {"kind": "open", "small": "OPEN UNTIL", "main": "DAY 7"}


def stamp_for(state: str) -> str:
    return {"sealed": "SEALED", "filed": "FILED"}.get(state, "")


def create_app(ctx: Context, port: int = 8766, drill_results: Path | None = None, showcase: bool | None = None) -> FastAPI:
    showcase = ctx.showcase if showcase is None else showcase
    app = FastAPI(title="Day Seven", docs_url=None, redoc_url=None, openapi_url=None)
    templates = Jinja2Templates(directory=str(HERE / "templates"))
    templates.env.filters["mask"] = mask
    templates.env.filters["agent_html"] = render_agent
    templates.env.filters["mask_text"] = redact.mask_text
    templates.env.filters["money"] = money
    templates.env.filters["basename"] = lambda p: str(p).replace("\\", "/").rsplit("/", 1)[-1]
    templates.env.filters["month_name"] = month_name
    app.mount("/static", StaticFiles(directory=str(HERE / "static")), name="static")
    allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}

    @app.middleware("http")
    async def guards(request: Request, call_next):
        host = request.headers.get("host", "")
        if host not in allowed:
            return PlainTextResponse("Wrong host.", status_code=400)
        if request.method == "POST":
            origin = request.headers.get("origin")
            if origin is None or urlsplit(origin).netloc != host:
                return PlainTextResponse("Same origin only.", status_code=403)
        response = await call_next(request)
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Cache-Control"] = "no-store"
        return response

    def page(request: Request, name: str, status: int = 200, **data) -> HTMLResponse:
        data.setdefault("error", None)
        shown = data.get("month") or (data.get("r") or {}).get("month") or data.get("last_month")
        shown = shown if name != "drill.html" and isinstance(shown, str) and MONTH.fullmatch(shown) else None
        data.update(showcase=showcase, nav={"drill.html": "drill", "about.html": "about"}.get(name, "months"), close_month=shown, build_here=(name == "home.html"),
                    close_link=f"/close/{shown}" if shown and ctx.db.get_close(shown) else None)
        return templates.TemplateResponse(request, name, data, status_code=status)

    def close_context(month: str, error: str | None = None) -> dict:
        close = ctx.db.get_close(month)
        rows = ctx.db.rows(month)
        for r in rows:
            r.change_text = change_text(r)
        findings = ctx.db.findings(month)
        blocked = any(f.blocking for f in findings)
        state = close["state"]
        taken = sum((r.percent for r in rows if r.percent is not None), Decimal("0"))
        # Usage that is on no row (shared use, or a customer with no deal). It is shown as one row so the column adds up.
        on_rows = sum((r.usage_usd for r in rows if r.usage_usd is not None), Decimal("0"))
        no_deal_usd = Decimal(close["total_usage_usd"]) - on_rows if rows and close.get("total_usage_usd") else Decimal("0")
        checked_once = state not in ("open", "sheet_built", "missed") or bool(findings)
        empty_text = ""
        if not rows:
            waiting = len([u for u in ctx.db.usage_rows(month) if u["customer_account"] != "OVERHEAD"])
            if not ctx.db.deals():
                empty_text = ("No Launched or Committed deals exist yet, so there is nothing to share out. "
                              f"The {waiting} usage line{'s' if waiting != 1 else ''} wait{'' if waiting != 1 else 's'} for a deal.")
            else:
                empty_text = "This close has no rows: none of the usage lines match a deal."
        missed_text = ""
        if state == "missed":
            refusals = {r.error_message for r in rows if r.error_code == "IMMUTABLE_ALLOCATION" and r.error_message}
            missed_text = (next(iter(refusals)) if refusals else "") or "AWS locked this month before the close was filed."
            missed_text = f"IMMUTABLE_ALLOCATION: {missed_text}" if refusals else missed_text
        latest = {}
        for n in ctx.db.notes(month):
            latest[n["step"]] = n
        return dict(empty_text=empty_text, agent_connected=ctx.agent is not None, ready_note=latest.get("ready"), cross_note=latest.get("crosscheck"),
                    month=month, close=close, rows=rows, findings=findings, blocked=blocked, notes=ctx.db.notes(month),
                    lock=lock_info(month, ctx.now()), label=LABELS.get(state, state), tone=TONES.get(state, ""),
                    stamp=stamp_for(state), seal=seal_for(state, lock_info(month, ctx.now())["locked"]), can_approve=(state == "awaiting_approval" and not blocked),
                    total_share=f"{taken:.2f}", no_deal_usd=f"{no_deal_usd:.2f}" if no_deal_usd > 0 else "",
                    checks_ran=len(precheck.CODES) if checked_once else 0, checks_found=len({f.code for f in findings}), unattributed=f"{shares.unattributed({r.key: format(r.percent, 'f') for r in rows if r.percent is not None}):.2f}",
                    only_unmatched=close.get("note") or "", missed_text=missed_text, error=error,
                    no_deal_lines=agent_steps.no_deal_lines(ctx, month), drafts=agent_steps.drafts(ctx, month),
                    draft_answers=[n for n in ctx.db.notes(month) if n["step"] == "draft"])

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request):
        now = ctx.now()
        last = prev_month(f"{now.year:04d}-{now.month:02d}")
        closes = []
        for c in ctx.db.closes():
            closes.append({**c, "label": LABELS.get(c["state"], c["state"]), "tone": TONES.get(c["state"], ""),
                           "stamp": stamp_for(c["state"]), "filed_utc": c["filed_utc"] or ""})
        closes.sort(key=lambda c: c["month"], reverse=True)
        return page(request, "home.html", last_month=last, lock=lock_info(last, now), closes=closes,
                    last_close=ctx.db.get_close(last))

    @app.get("/close/{month}", response_class=HTMLResponse)
    def close_page(request: Request, month: str):
        if not MONTH.fullmatch(month) or ctx.db.get_close(month) is None:
            return page(request, "home.html", status=404, last_month=month if MONTH.fullmatch(month) else "?",
                        lock=lock_info(month if MONTH.fullmatch(month) else prev_month(f"{ctx.now().year:04d}-{ctx.now().month:02d}"), ctx.now()),
                        closes=[], last_close=None, error=f"There is no close for {month}. Build it first.")
        return page(request, "close.html", **close_context(month))

    @app.post("/close/{month}/approve")
    def approve(request: Request, month: str, approver: str = Form(""), confirm_month: str = Form("")):
        if not MONTH.fullmatch(month) or ctx.db.get_close(month) is None:
            return page(request, "home.html", status=404, last_month="?", lock=lock_info(prev_month(f"{ctx.now().year:04d}-{ctx.now().month:02d}"), ctx.now()),
                        closes=[], last_close=None, error=f"There is no close for {month}.")
        try:
            close_mod.approve(ctx, month, approver, confirm_month)
        except (ValueError, close_mod.StateError) as exc:
            return page(request, "close.html", status=400, **close_context(month, error=str(exc)))
        return RedirectResponse(f"/close/{month}", status_code=303)

    def _step(request: Request, month: str, action):
        if not MONTH.fullmatch(month) or ctx.db.get_close(month) is None:
            return PlainTextResponse(f"There is no close for {month}.", status_code=404)
        try:
            action()
        except (ValueError, close_mod.StateError, filing.NotApproved) as exc:
            return page(request, "close.html", status=400, **close_context(month, error=str(exc)))
        except Exception as exc:  # AWS can fail in many ways; the page must stay up
            return page(request, "close.html", status=502, **close_context(month, error=f"AWS did not answer: {type(exc).__name__}: {str(exc)[:200]}"))
        return RedirectResponse(f"/close/{month}", status_code=303)

    @app.post("/close/{month}/check")
    def check_step(request: Request, month: str):
        return _step(request, month, lambda: close_mod.check(ctx, month))

    @app.post("/close/{month}/send")
    def send_step(request: Request, month: str):
        return _step(request, month, lambda: close_mod.send(ctx, month))

    @app.post("/close/{month}/file")
    def file_step(request: Request, month: str):
        return _step(request, month, lambda: filing.file(ctx, month))

    @app.post("/build")
    async def build_step(request: Request, month: str = Form(""), kind: str = Form("tenant"), usage: UploadFile = File(...)):
        def home_error(message: str, status: int):
            now = ctx.now()
            last = prev_month(f"{now.year:04d}-{now.month:02d}")
            closes = [{**c, "label": LABELS.get(c["state"], c["state"]), "tone": TONES.get(c["state"], ""),
                       "stamp": stamp_for(c["state"]), "filed_utc": c["filed_utc"] or ""} for c in ctx.db.closes()]
            return page(request, "home.html", status=status, last_month=last, lock=lock_info(last, now), closes=closes,
                        last_close=ctx.db.get_close(last), error=message)
        if not MONTH.fullmatch(month):
            return home_error("A month looks like 2026-12.", 400)
        data = await usage.read()
        if len(data) > 5_000_000:
            return home_error("The file is larger than 5 MB.", 400)
        folder = ctx.inbox_dir
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"usage-{month}.csv"
        path.write_bytes(data)
        try:
            source = usage_mod.CostExplorerCsv(path) if kind == "costexplorer" else usage_mod.TenantCsv(path)
            close_mod.build(ctx, month, source)
        except (ValueError, close_mod.StateError, UnicodeDecodeError) as exc:
            return home_error(str(exc), 400)
        except Exception as exc:
            return home_error(f"AWS did not answer: {type(exc).__name__}: {str(exc)[:200]}", 502)
        return RedirectResponse(f"/close/{month}", status_code=303)

    @app.post("/close/{month}/ask/{step}")
    def ask(request: Request, month: str, step: str):
        if step not in ("ready", "crosscheck"):
            return PlainTextResponse("Unknown step.", status_code=404)
        if not MONTH.fullmatch(month) or ctx.db.get_close(month) is None:
            return PlainTextResponse(f"There is no close for {month}.", status_code=404)
        if ctx.agent is None:
            return page(request, "close.html", status=400, **close_context(month, error="No agent is connected."))
        try:
            (agent_steps.ready if step == "ready" else agent_steps.crosscheck)(ctx, month)
        except Exception as exc:  # the agent door can fail in many ways; the page must stay up
            return page(request, "close.html", status=502,
                        **close_context(month, error=f"The agent did not answer: {type(exc).__name__}: {str(exc)[:200]}"))
        return RedirectResponse(f"/close/{month}#agent", status_code=303)

    def _draft_fail(request: Request, month: str, message: str, status: int = 400):
        return page(request, "close.html", status=status, **close_context(month, error=message))

    @app.post("/close/{month}/draft")
    def draft_step(request: Request, month: str, customer: str = Form(""), industry: str = Form(""), website: str = Form(""), country: str = Form("")):
        """Ask the agent for a draft deal for one customer that has usage and no deal (one agent message)."""
        if not MONTH.fullmatch(month) or ctx.db.get_close(month) is None:
            return PlainTextResponse(f"There is no close for {month}.", status_code=404)
        line = next((x for x in agent_steps.no_deal_lines(ctx, month) if x["key"] == customer), None)
        if line is None:
            return _draft_fail(request, month, "That customer has a deal, or has no usage in this close, so there is nothing to draft.")
        try:
            agent_steps.ask_draft(ctx, month, line["account"], industry, website, country)
        except ValueError as exc:
            return _draft_fail(request, month, str(exc))
        except Exception as exc:  # the agent door can fail in many ways; the page must stay up
            return _draft_fail(request, month, f"The agent did not answer: {type(exc).__name__}: {str(exc)[:200]}", 502)
        return RedirectResponse(f"/close/{month}#drafts", status_code=303)

    @app.post("/close/{month}/draft/{approval_id}/decide")
    def decide_step(request: Request, month: str, approval_id: str, decision: str = Form(""), by: str = Form(""), message: str = Form("")):
        """A named person approves, rejects or changes a draft. No name, no decision."""
        if not MONTH.fullmatch(month) or ctx.db.get_close(month) is None:
            return PlainTextResponse(f"There is no close for {month}.", status_code=404)
        try:
            known = ctx.approvals.get(approval_id)
        except KeyError:
            return PlainTextResponse("There is no such draft request.", status_code=404)
        if known["subject"].split(" ", 1)[0] != month:       # a request belongs to the month it was asked for
            return PlainTextResponse("There is no such draft request in this month.", status_code=404)
        if ctx.agent is None:
            return _draft_fail(request, month, "No agent is connected. Start with a key file to decide.")
        try:
            agent_steps.decide_draft(ctx, approval_id, decision, by, message)
        except (ValueError, PcError) as exc:
            return _draft_fail(request, month, str(exc))
        except Exception as exc:
            return _draft_fail(request, month, f"The agent did not answer: {type(exc).__name__}: {str(exc)[:200]}", 502)
        return RedirectResponse(f"/close/{month}#drafts", status_code=303)

    @app.post("/close/{month}/sendback")
    def sendback(request: Request, month: str, approver: str = Form(""), note: str = Form("")):
        if not MONTH.fullmatch(month) or ctx.db.get_close(month) is None:
            return page(request, "home.html", status=404, last_month="?", lock=lock_info(prev_month(f"{ctx.now().year:04d}-{ctx.now().month:02d}"), ctx.now()),
                        closes=[], last_close=None, error=f"There is no close for {month}.")
        try:
            close_mod.send_back(ctx, month, approver, note)
        except (ValueError, close_mod.StateError) as exc:
            return page(request, "close.html", status=400, **close_context(month, error=str(exc)))
        return RedirectResponse(f"/close/{month}", status_code=303)

    @app.get("/receipt/{month}", response_class=HTMLResponse)
    def receipt_page(request: Request, month: str):
        if not MONTH.fullmatch(month):
            return page(request, "receipt.html", status=404, r=receipts.receipt(ctx.db, "2000-01"), stamp="", seal=seal_for("open", False), error="That is not a month.")
        data = receipts.receipt(ctx.db, month, drafts=agent_steps.drafts(ctx, month))
        return page(request, "receipt.html", r=data, stamp=stamp_for(data["state"]),
                    seal=seal_for(data["state"], lock_info(month, ctx.now())["locked"]))

    @app.get("/drill", response_class=HTMLResponse)
    def drill_page(request: Request):
        path = drill_results or DRILL_RESULTS
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
        live_path = path.with_name("results-live.json")
        live = json.loads(live_path.read_text(encoding="utf-8")) if live_path.exists() else None
        return page(request, "drill.html", d=data, live=live)

    @app.get("/about", response_class=HTMLResponse)
    def about_page(request: Request):
        return page(request, "about.html", catalog=ctx.settings.catalog)

    @app.get("/favicon.ico")
    def favicon():
        return PlainTextResponse("", status_code=204)

    @app.get("/api/status")
    def api_status():
        return JSONResponse({"closes": [{"month": c["month"], "state": c["state"]} for c in ctx.db.closes()]})

    return app
