import pytest
import json

from day_seven import drill


def test_twenty_cases_are_planted():
    cases = drill.load_cases()
    assert len(cases) == 20 and len({c["id"] for c in cases}) == 20


def test_drill_writes_predictions_before_results_and_marks_not_run_live(tmp_path):
    summary = drill.run(tmp_path)
    assert (tmp_path / "predictions.json").stat().st_mtime_ns <= (tmp_path / "results.json").stat().st_mtime_ns
    assert summary["cases"] == 20 and summary["run_live"] is False
    assert all(r["run_live"] is False and r["ran_on"] == "kit stand in" for r in summary["results"])
    on_disk = json.loads((tmp_path / "results.json").read_text(encoding="utf-8"))
    assert on_disk["matched"] + on_disk["missed"] == 20


def test_drill_verdicts_for_the_named_cases(tmp_path):
    by = {r["case"]: r for r in drill.run(tmp_path)["results"]}
    assert by["cap-just-under"]["actual_verdict"] == "OK" and by["cap-exactly-100"]["actual_verdict"] == "OK"
    assert by["cap-just-over"]["actual_verdict"] == "ALLOCATION_CAP_EXCEEDED"
    assert by["unknown-opportunity"]["actual_verdict"] == "RESOURCE_NOT_FOUND"
    assert by["percent-3-decimals"]["actual_verdict"] == "NOT_SENT"
    assert by["update-without-allocation-id"]["actual_verdict"] == "NOT_SENT"
    assert by["locked-month"]["actual_verdict"] == "IMMUTABLE_ALLOCATION"
    assert by["month-too-old"]["actual_verdict"] == "IMMUTABLE_ALLOCATION"
    assert by["stale-revision"]["actual_verdict"] == "ConflictException"
    assert by["rows-251"]["actual_verdict"] == "OK" and len(by["rows-251"]["actual"]) == 251
    assert by["set-inactive"]["actual_verdict"] == "OK"
    assert by["refile-no-change"]["actual_verdict"] == "NOTHING_TO_SEND"
    assert by["overhead-only"]["actual_verdict"] == "NOTHING_TO_SEND"
    assert by["two-deals-one-account"]["actual_verdict"] == "OK"


def test_drill_keeps_misses(tmp_path):
    summary = drill.run(tmp_path, predictor=lambda rows, facts: {r.key: "OK" for r in rows})
    assert summary["missed"] >= 3
    missed = [r for r in json.loads((tmp_path / "results.json").read_text(encoding="utf-8"))["results"] if not r["match"]]
    assert len(missed) == summary["missed"] and all(m["predicted"] != m["actual"] for m in missed)
    assert "cap-just-over" in {m["case"] for m in missed}


def test_eleven_digit_account_is_refused_before_sending(tmp_path):
    summary = drill.run(tmp_path)
    case = {r["case"]: r for r in summary["results"]}["account-11-digits"]
    assert case["predicted_verdict"] == case["actual_verdict"] == "NOT_SENT" and case["match"]
    assert summary["missed"] == 0


def test_the_validator_gives_the_service_length_rule():
    import pytest
    from day_seven import validate
    row = {"Action": "CREATE", "EntityType": "OPPORTUNITY", "EntityIdentifier": "O1", "CustomerAwsAccountId": "12345678901",
           "RevenueSharePercent": "10.00", "EffectiveFrom": "2026-12-01", "EffectiveUntil": "2026-12-31"}
    body = {"Catalog": "Sandbox", "RevenueAttributionIdentifier": "ra-" + "a" * 13, "RevenueAttributionRevision": "1",
            "ClientToken": "x" * 16, "Description": "d", "RevenueShareAllocations": [row]}
    with pytest.raises(ValueError, match=r"(?s)Refused before sending.*CustomerAwsAccountId.*min length: 12"):
        validate.check_task(body)
    row["CustomerAwsAccountId"] = "123456789012"
    validate.check_task(body)


# ---- the live drill, tested on the stand in (it is never run live by a test)
def active(world, months=("2026-11", "2026-12")):
    from day_seven import revenue_ops
    return [e for m in months for e in revenue_ops.month_entries(world, m) if e["Status"] == "ACTIVE"]


def test_live_drill_refuses_when_no_launched_opportunity_exists(world, tmp_path):
    for record in world.fake.opportunities.values():
        record["LifeCycle"]["Stage"] = "Prospect"
    with pytest.raises(drill.NoLaunchedOpportunity, match="no Launched opportunity"):
        drill.run_live(world, tmp_path)
    assert not (tmp_path / "results-live.json").exists()


def test_live_drill_files_each_case_and_keeps_the_real_verdict_beside_the_prediction(world, tmp_path):
    summary = drill.run_live(world, tmp_path)
    assert summary["run_live"] is True and summary["ran"] + summary["skipped"] == 20
    by = {r["case"]: r for r in summary["results"]}
    assert by["cap-just-over"]["actual_verdict"] == "ALLOCATION_CAP_EXCEEDED" and by["cap-just-over"]["predicted_verdict"] == "ALLOCATION_CAP_EXCEEDED"
    assert by["account-11-digits"]["actual_verdict"] == "NOT_SENT"
    assert by["rows-251"]["skipped"].startswith("needs 251 Launched opportunities")
    assert "two Launched opportunities on one AWS account" in by["two-deals-one-account"]["skipped"]
    assert all(r["run_live"] for r in summary["results"] if "skipped" not in r)
    assert (tmp_path / "predictions-live.json").stat().st_mtime_ns <= (tmp_path / "results-live.json").stat().st_mtime_ns
    assert not (tmp_path / "results.json").exists()  # the stand in file is not touched


def test_live_drill_makes_no_new_attribution(world, tmp_path):
    before = set(world.fake.attributions)
    drill.run_live(world, tmp_path)
    assert set(world.fake.attributions) == before


def test_live_drill_sets_every_entry_it_made_to_inactive(world, tmp_path):
    summary = drill.run_live(world, tmp_path)
    assert active(world) == []
    assert any(e["Status"] == "INACTIVE" for e in revenue_ops_entries(world))        # it did make entries
    assert all(r["cleaned"] >= 0 for r in summary["results"] if "skipped" not in r)
    assert sum(r["cleaned"] for r in summary["results"] if "skipped" not in r) > 0


def revenue_ops_entries(world):
    from day_seven import revenue_ops
    return [e for m in ("2026-11", "2026-12") for e in revenue_ops.month_entries(world, m)]


def test_each_case_starts_clean_so_the_cap_cases_do_not_see_earlier_entries(world, tmp_path):
    by = {r["case"]: r for r in drill.run_live(world, tmp_path)["results"]}
    assert by["cap-just-under"]["actual_verdict"] == "OK" and by["cap-exactly-100"]["actual_verdict"] == "OK"
    assert by["normal-one-customer"]["actual_verdict"] == "OK"          # 100.00 on a key an earlier case used
    assert by["cap-just-over"]["actual_verdict"] == "ALLOCATION_CAP_EXCEEDED"


def test_cases_use_the_open_months_and_month_bound_cases_keep_their_month(world, tmp_path):
    by = {r["case"]: r for r in drill.run_live(world, tmp_path)["results"]}
    assert by["locked-month"]["month"] == "2026-11" and by["month-too-old"]["month"] == "2026-09"
    months = {r["month"] for r in by.values() if "skipped" not in r and r["case"] not in ("locked-month", "month-too-old")}
    assert months == {"2026-11", "2026-12"}                              # alternating between the two open months


def test_cases_that_need_a_known_entry_run_first(world, tmp_path):
    order = [r["case"] for r in drill.run_live(world, tmp_path)["results"]]
    assert order.index("set-inactive") < order.index("cap-just-under")
    assert order.index("refile-no-change") < order.index("cap-just-under")


def test_a_reactivated_entry_is_said_in_the_result(world, tmp_path):
    by = {r["case"]: r for r in drill.run_live(world, tmp_path)["results"]}
    assert sum(r.get("reactivated_rows", 0) for r in by.values()) > 0


def test_live_drill_refuses_an_attribution_that_holds_active_entries_in_its_months(world, tmp_path):
    from pckit import revenue
    from day_seven import revenue_ops
    d = world.db.deals() or __import__("day_seven.deals", fromlist=["refresh"]).refresh(world)
    first, last = revenue.month_bounds(2026, 12)
    revenue.start_allocations(world.settings, world.attribution_id, revenue_ops.latest_revision(world), [{
        "Action": "CREATE", "EntityType": "OPPORTUNITY", "EntityIdentifier": d[0].entity_id,
        "CustomerAwsAccountId": d[0].customer_account, "RevenueSharePercent": "5.00", "EffectiveFrom": first,
        "EffectiveUntil": last}], "a real close", client=world.revenue)
    revenue.wait_task(world.settings, world.attribution_id, sleep=lambda s: None, client=world.revenue)
    with pytest.raises(drill.AttributionNotClean, match="active entries"):
        drill.run_live(world, tmp_path)
    assert len(active(world)) == 1                                       # the existing entry was not touched
    assert not (tmp_path / "predictions-live.json").exists()


def test_a_case_that_needs_its_own_attribution_is_skipped_with_the_reason(world, tmp_path):
    cases = [{"id": "x", "title": "x", "month": "2026-12", "needs_own_attribution": "it moves the revision of the whole attribution",
              "rows": [{"deal": "a", "percent": "10.00"}]},
             {"id": "y", "title": "y", "month": "2026-12", "rows": [{"deal": "a", "percent": "10.00"}]}]
    by = {r["case"]: r for r in drill.run_live(world, tmp_path, cases=cases)["results"]}
    assert by["x"]["skipped"] == "needs its own attribution: it moves the revision of the whole attribution"
    assert by["y"]["actual_verdict"] == "OK"
    assert active(world) == []


def test_a_failing_case_is_cleaned_up_and_reported_and_the_run_goes_on(world, tmp_path, monkeypatch):
    real = drill.actual
    def boom(case, prep):
        if case["id"] == "cap-exactly-100":
            real({**case, "rows": case["rows"][:1]}, prep)             # it files one row, then the run breaks
            raise RuntimeError("the network dropped")
        return real(case, prep)
    monkeypatch.setattr(drill, "actual", boom)
    by = {r["case"]: r for r in drill.run_live(world, tmp_path)["results"]}
    assert "network dropped" in by["cap-exactly-100"]["error"] and by["cap-exactly-100"]["match"] is None
    assert by["cap-just-over"]["actual_verdict"] == "ALLOCATION_CAP_EXCEEDED"
    assert active(world) == []


def test_live_drill_keeps_misses(world, tmp_path):
    summary = drill.run_live(world, tmp_path, predictor=lambda rows, facts: {r.key: "OK" for r in rows})
    assert summary["missed"] >= 3 and any(r.get("match") is False for r in summary["results"])
    assert active(world) == []


def test_the_note_about_the_cap_assumption_is_in_the_file(world, tmp_path):
    summary = drill.run_live(world, tmp_path)
    assert "INACTIVE" in summary["assumption"] and "cap" in summary["assumption"]


def test_each_result_says_which_findings_stop_the_case_before_it_is_sent(tmp_path):
    by = {r["case"]: r for r in drill.run(tmp_path)["results"]}
    assert by["duplicate-key"]["stopped_by"] == ["DUPLICATE_KEY"]
    assert "CAP" in by["cap-just-over"]["stopped_by"]
    assert "MONTH_LOCKED" in by["locked-month"]["stopped_by"]
    assert by["normal-five-customers"]["stopped_by"] == [] and by["cap-exactly-100"]["stopped_by"] == []
