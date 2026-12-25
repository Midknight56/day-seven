"""The drill: planted cases, our prediction first, then the verdict of the service.

On the kit's stand in the run says so on every result: `run_live` is false. A case is marked live only when the
real Sandbox answered it. Misses stay in the file and on the page.
"""
from __future__ import annotations

import json
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import yaml
from botocore.exceptions import ClientError
from pckit import revenue

from . import demo, diff, filing, precheck, revenue_ops
from .context import Context
from .demo import ManualClock
from .models import CREATE, NONE, OPPORTUNITY, RowDraft, UPDATE

CASES = Path(__file__).resolve().parents[2] / "drill" / "cases.yaml"
GHOST = "O0000000001"
NOTHING = "NOTHING_TO_SEND"


def load_cases(path: Path | str = CASES) -> list[dict]:
    cases = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if len({c["id"] for c in cases}) != len(cases):
        raise ValueError("Two cases share an id.")
    return cases


@dataclass
class Prepared:
    ctx: Context
    rows: list[RowDraft]
    facts: precheck.Facts
    clock: ManualClock


def _when(case: dict) -> datetime:
    if case.get("now"):
        return datetime.fromisoformat(case["now"].replace("Z", "+00:00"))
    year, mon = int(case["month"][:4]), int(case["month"][5:7])
    return datetime(year, mon, 10, 12, 0, tzinfo=timezone.utc)


def _stand_in(case: dict, root: Path) -> tuple[Context, ManualClock, dict[str, str], dict[str, str]]:
    clock = ManualClock(_when(case))
    ctx = demo.build_world(root, clock)
    ids = {letter: d.entity_id for letter, d in zip("abcde", _deals(ctx))}
    accounts = {letter: demo.CUSTOMERS[i][1] for i, letter in enumerate("abcde")}
    if case.get("extra_deal"):
        extra = case["extra_deal"]
        ids[extra["name"]] = demo.add_deal(ctx, "Second deal (fictional)", accounts[extra["account_of"]])
        accounts[extra["name"]] = accounts[extra["account_of"]]
    ids["ghost"], accounts["ghost"] = GHOST, "123456789012"
    return ctx, clock, ids, accounts


def _deals(ctx: Context):
    from . import deals
    return deals.refresh(ctx)


def _rows_for(case: dict, ctx: Context, ids: dict, accounts: dict) -> list[RowDraft]:
    month = case["month"]
    rows: list[RowDraft] = []
    if case.get("bulk"):
        pool = ids.get("_pool")
        for i in range(case["bulk"]):
            if pool is not None:
                oid, account = pool[i]
            else:
                account = f"{800000000000 + i}"
                oid = demo.add_deal(ctx, f"Bulk {i} (fictional)", account)
            rows.append(RowDraft(month=month, entity_type=OPPORTUNITY, entity_id=oid, customer_account=account,
                                 percent=Decimal("0.01"), stage="Launched", action=""))
        return rows
    for spec in case.get("rows", []):
        key = spec["deal"]
        rows.append(RowDraft(month=month, entity_type=OPPORTUNITY, entity_id=ids[key],
                             customer_account=spec.get("account", accounts[key]), percent=Decimal(spec["percent"]),
                             stage="Launched" if key != "ghost" else "", action=spec.get("action", ""),
                             allocation_id=spec.get("alloc", "") if "alloc" in spec else "\x00"))
    return rows


def _prior(case: dict, ctx: Context, clock: ManualClock | None, ids: dict, accounts: dict) -> None:
    if not case.get("prior"):
        return
    wanted = None
    if clock is not None:
        wanted, clock.t = clock.t, datetime(int(case["month"][:4]), int(case["month"][5:7]), 2, tzinfo=timezone.utc)
    first, last = revenue.month_bounds(int(case["month"][:4]), int(case["month"][5:7]))
    left = {(e["EntityType"], e["EntityIdentifier"], e["CustomerAwsAccountId"]): e
            for e in revenue_ops.month_entries(ctx, case["month"])}
    changes = []
    for p in case["prior"]:
        change = {"Action": "CREATE", "EntityType": OPPORTUNITY, "EntityIdentifier": ids[p["deal"]],
                  "CustomerAwsAccountId": accounts[p["deal"]], "RevenueSharePercent": p["percent"],
                  "EffectiveFrom": first, "EffectiveUntil": last}
        old = left.get((OPPORTUNITY, ids[p["deal"]], accounts[p["deal"]]))
        if old is not None:   # an entry from an earlier case is INACTIVE: bring it back, do not make a second one
            change.update(Action="UPDATE", RevenueAttributionAllocationId=old["RevenueAttributionAllocationId"], Status="ACTIVE")
        changes.append(change)
    revenue.start_allocations(ctx.settings, ctx.attribution_id, revenue_ops.latest_revision(ctx), changes, "drill setup", client=ctx.revenue)
    revenue.wait_task(ctx.settings, ctx.attribution_id, sleep=ctx.sleep, client=ctx.revenue)
    if clock is not None:
        clock.t = wanted


def prepare(case: dict, root: Path) -> Prepared:
    ctx, clock, ids, accounts = _stand_in(case, root)
    return _prepare(case, ctx, clock, ids, accounts)


def _prepare(case: dict, ctx: Context, clock: ManualClock | None, ids: dict, accounts: dict) -> Prepared:
    _prior(case, ctx, clock, ids, accounts)
    rows = _rows_for(case, ctx, ids, accounts)
    existing = revenue_ops.month_entries(ctx, case["month"])
    explicit = [r for r in rows if r.action]
    derived = diff.apply([r for r in rows if not r.action], existing, [])
    for r in explicit:
        r.allocation_id = "" if r.allocation_id == "\x00" else r.allocation_id
    rows = [r for r in derived if not r.inactivate or r.key in {x.key for x in rows}] + explicit
    latest = revenue_ops.latest_revision(ctx)
    facts = precheck.Facts(month=case["month"], now=ctx.now(), known=lambda e: e != GHOST, existing=existing,
                           latest_revision=latest, revision_at_build=latest)
    return Prepared(ctx, rows, facts, clock)


def _label(key) -> str:
    return f"{key[1]}:{key[2]}"


def _verdict(per_row: dict[str, str]) -> str:
    if not per_row:
        return NOTHING
    bad = sorted({v for v in per_row.values() if v != "OK"})
    return "OK" if not bad else "+".join(bad)


def actual(case: dict, prep: Prepared) -> dict[str, str]:
    sendable = [r for r in prep.rows if r.action in (CREATE, UPDATE)]
    if not sendable:
        return {}
    ctx = prep.ctx
    if case.get("stale_revision"):
        revision_now = int(revenue_ops.latest_revision(ctx))
        # move the revision, then start a task on the old one
        other = prep.rows[0]
        first, last = revenue.month_bounds(int(case["month"][:4]), int(case["month"][5:7]))
        revenue.start_allocations(ctx.settings, ctx.attribution_id, str(revision_now), [{
            "Action": "CREATE", "EntityType": OPPORTUNITY, "EntityIdentifier": other.entity_id,
            "CustomerAwsAccountId": other.customer_account, "RevenueSharePercent": "1.00", "EffectiveFrom": first,
            "EffectiveUntil": last}], "drill mover", client=ctx.revenue)
        revenue.wait_task(ctx.settings, ctx.attribution_id, sleep=lambda s: None, client=ctx.revenue)
        try:
            revenue.start_allocations(ctx.settings, ctx.attribution_id, str(revision_now),
                                      [filing.change_for(r, case["month"]) for r in sendable], "drill stale", client=ctx.revenue)
            return {_label(r.key): "OK" for r in sendable}
        except ClientError as exc:
            return {_label(r.key): exc.response["Error"]["Code"] for r in sendable}
    try:
        result = filing.submit(ctx, case["month"], sendable, label="Drill")
    except ValueError:
        return {_label(r.key): "NOT_SENT" for r in sendable}
    return {_label(k): ("OK" if o.status == "filed" else o.code) for k, o in result.outcomes.items()}


def expected(case: dict, prep: Prepared, predictor: Callable = precheck.predict) -> dict[str, str]:
    sendable = [r for r in prep.rows if r.action in (CREATE, UPDATE)]
    if not sendable:
        return {}
    if case.get("stale_revision"):
        return {_label(r.key): "ConflictException" for r in sendable}
    return {_label(k): v for k, v in predictor(sendable, prep.facts).items()}


def run(out_dir: Path | str, cases: list[dict] | None = None, predictor: Callable = precheck.predict) -> dict:
    """Run every case on the stand in. Writes predictions.json first, then results.json."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    cases = cases if cases is not None else load_cases()
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        prepared = [(case, prepare(case, Path(tmp) / case["id"])) for case in cases]
        predictions = {case["id"]: expected(case, prep, predictor) for case, prep in prepared}
        (out / "predictions.json").write_text(json.dumps({"written_utc": stamp, "predictions": predictions}, indent=2), encoding="utf-8")
        results = []
        for case, prep in prepared:
            got = actual(case, prep)
            want = predictions[case["id"]]
            results.append({"case": case["id"], "title": case["title"], "month": case["month"], "predicted": want,
                            "actual": got, "predicted_verdict": _verdict(want), "actual_verdict": _verdict(got),
                            "match": want == got, "run_live": False, "ran_on": "kit stand in",
                            # Day Seven's own checks: the findings that would stop this case before anything is sent
                            "stopped_by": sorted({f.code for f in precheck.run(prep.rows, prep.facts)})})
    summary = {"ran_utc": stamp, "ran_on": "kit stand in", "run_live": False, "cases": len(results),
               "matched": sum(1 for r in results if r["match"]), "missed": sum(1 for r in results if not r["match"]),
               "results": results}
    (out / "results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


class NoLaunchedOpportunity(RuntimeError):
    """The live drill needs at least one Launched opportunity."""


class AttributionNotClean(RuntimeError):
    """The attribution already holds active entries in the months the drill uses."""


ASSUMPTION = ("Each case's entries are set INACTIVE before the next case. This assumes INACTIVE entries do not count "
              "toward the 100 percent cap (the guide counts ACTIVE shares). If a cap case misses after the first case, "
              "that assumption is the first suspect.")


def _skip_reason(case: dict, launched: list) -> str:
    if case.get("needs_own_attribution"):
        return f"needs its own attribution: {case['needs_own_attribution']}"
    if case.get("extra_deal"):
        return "needs two Launched opportunities on one AWS account, and the Sandbox cannot make one"
    need = case["bulk"] if case.get("bulk") else len({r["deal"] for r in case.get("rows", []) if r["deal"] != "ghost"} |
                                                      {p["deal"] for p in case.get("prior", [])})
    if need > len(launched):
        return f"needs {need} Launched opportunities, the Sandbox has {len(launched)}"
    return ""


def _open_months(ctx: Context) -> list[str]:
    from pckit import clock
    from .models import parse_month, prev_month
    now = ctx.now()
    current = f"{now.year:04d}-{now.month:02d}"
    last = prev_month(current)
    return [current] + ([last] if clock.is_open(now, *parse_month(last)) else [])


def _active_in(ctx: Context, months) -> list[dict]:
    return [e for m in sorted(months) for e in revenue_ops.month_entries(ctx, m) if e.get("Status") == "ACTIVE"]


def _reset(ctx: Context, months) -> int:
    """Set every ACTIVE entry in these months to INACTIVE, so the next case starts clean. Returns how many."""
    entries = _active_in(ctx, months)
    for start in range(0, len(entries), filing.BATCH):
        chunk = entries[start:start + filing.BATCH]
        changes = [{"Action": "UPDATE", "RevenueAttributionAllocationId": e["RevenueAttributionAllocationId"],
                    "EntityType": e["EntityType"], "EntityIdentifier": e["EntityIdentifier"],
                    "CustomerAwsAccountId": e["CustomerAwsAccountId"], "RevenueSharePercent": e["RevenueSharePercent"],
                    "EffectiveFrom": e["EffectiveFrom"], "EffectiveUntil": e["EffectiveUntil"], "Status": "INACTIVE"}
                   for e in chunk]
        revenue.start_allocations(ctx.settings, ctx.attribution_id, revenue_ops.latest_revision(ctx), changes,
                                  "Day Seven drill reset", client=ctx.revenue)
        task = revenue.wait_task(ctx.settings, ctx.attribution_id, sleep=ctx.sleep, client=ctx.revenue)
        if task["Status"] != "COMPLETE":
            raise AttributionNotClean(f"Could not set the drill's entries to INACTIVE: {task.get('ErrorDetailList')}")
    return len(entries)


def run_live(ctx: Context, out_dir: Path | str, cases: list[dict] | None = None, predictor: Callable = precheck.predict) -> dict:
    """File each case in the Sandbox and keep the real verdict beside the prediction.

    One attribution for the whole drill: the one already attached. The service cannot remove an attribution, so none
    is made. Cases are kept apart in time instead: each runs in an open month (alternating, unless the rule under test
    is tied to its month) and every entry it made is set INACTIVE before the next case. Cases that need a known entry
    run first. A case that needs more Launched opportunities than the Sandbox holds, or its own attribution, is
    skipped and says why. Refuses to start without a Launched opportunity, and when the attribution already holds
    active entries in the months it would use (they could be a real close). Each prediction is written before the
    case is sent."""
    from dataclasses import replace
    from . import deals
    from .db import Db
    launched = [d for d in deals.refresh(ctx) if d.stage == "Launched"]
    if not launched:
        raise NoLaunchedOpportunity(
            "The live drill cannot start: the Sandbox has no Launched opportunity, and AWS only takes a revenue "
            "share for a Launched one.")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    cases = cases if cases is not None else load_cases()
    open_months = _open_months(ctx)
    plan = []
    for case in sorted(cases, key=lambda c: 0 if c.get("prior") else 1):   # stable: cases with a known entry go first
        used = case["month"] if case.get("month_bound") else open_months[len([p for p in plan if not p[0].get("month_bound")]) % len(open_months)]
        plan.append(({**case, "month": used, "now": None}, case))
    months = {c["month"] for c, _ in plan}
    drill_ctx = replace(ctx, db=Db(ctx.settings.data_dir / "drill-live" / "dayseven.db"))   # tasks stay out of the real close
    drill_ctx.db.set_setting("attribution_id", ctx.attribution_id)
    holding = _active_in(drill_ctx, months)
    if holding:
        raise AttributionNotClean(
            f"The attribution already holds {len(holding)} active entries in {', '.join(sorted(months))}. "
            "They could be a real close, and the drill would change shares. Use an empty attribution.")
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    predictions: dict[str, dict] = {}
    results = []
    for case, original in plan:
        base = {"case": case["id"], "title": case["title"], "month": case["month"]}
        reason = _skip_reason(case, launched)
        if reason:
            results.append({**base, "skipped": reason, "match": None, "run_live": False})
            continue
        ids = {letter: d.entity_id for letter, d in zip("abcde", launched)}
        accounts = {letter: d.customer_account for letter, d in zip("abcde", launched)}
        ids["ghost"], accounts["ghost"] = GHOST, launched[0].customer_account
        if case.get("bulk"):
            ids["_pool"] = [(d.entity_id, d.customer_account) for d in launched]
        result = {**base, "run_live": True, "ran_on": "AWS Partner Central Sandbox"}
        try:
            prep = _prepare(case, drill_ctx, None, ids, accounts)
            want = expected(case, prep, predictor)
            predictions[case["id"]] = want
            (out / "predictions-live.json").write_text(json.dumps({"written_utc": stamp, "predictions": predictions}, indent=2), encoding="utf-8")
            result["reactivated_rows"] = sum(1 for r in prep.rows if r.action == UPDATE and not r.inactivate and r.allocation_id and not r.manual)
            got = actual(case, prep)
            result.update(predicted=want, actual=got, predicted_verdict=_verdict(want), actual_verdict=_verdict(got),
                          match=want == got)
        except Exception as exc:  # the run goes on; the cleanup below still runs
            result.update(error=f"{type(exc).__name__}: {str(exc)[:200]}", match=None)
        finally:
            result["cleaned"] = _reset(drill_ctx, months)
        results.append(result)
    ran = [r for r in results if r["run_live"]]
    scored = [r for r in ran if r["match"] is not None]
    summary = {"ran_utc": stamp, "ran_on": "AWS Partner Central Sandbox", "run_live": True, "attribution": "one, already attached",
               "assumption": ASSUMPTION, "cases": len(results), "ran": len(ran), "skipped": len(results) - len(ran),
               "matched": sum(1 for r in scored if r["match"]), "missed": sum(1 for r in scored if not r["match"]),
               "results": results}
    (out / "results-live.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary
