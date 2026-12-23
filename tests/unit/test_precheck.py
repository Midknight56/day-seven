from datetime import datetime, timezone
from decimal import Decimal

from day_seven import precheck
from day_seven.models import RowDraft, CREATE, UPDATE, NONE

ACC = "123456789012"
NOW = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)


def row(entity="O1", pct="40.00", acc=ACC, action=CREATE, **kw):
    return RowDraft(month=kw.pop("month", "2026-12"), entity_type="OPPORTUNITY", entity_id=entity,
                    customer_account=acc, percent=None if pct is None else Decimal(pct), usage_usd=Decimal("1"),
                    action=action, stage=kw.pop("stage", "Launched"), **kw)


def facts(**kw):
    base = dict(month="2026-12", now=NOW, known=lambda e: True, existing=[], latest_revision="1", revision_at_build="1")
    base.update(kw)
    return precheck.Facts(**base)


def codes(rows, **kw):
    return sorted({f.code for f in precheck.run(rows, facts(**kw))})


def test_precheck_clean_rows_have_no_findings():
    assert codes([row("O1", "60.00"), row("O2", "40.00")]) == []


def test_precheck_cap():
    assert codes([row("O1", "60.00"), row("O2", "40.01")]) == ["CAP"]


def test_precheck_cap_exactly_100_is_fine():
    assert codes([row("O1", "60.00"), row("O2", "40.00")]) == []


def test_precheck_cap_counts_entries_for_offers_that_the_sheet_does_not_hold():
    offer = {"EntityType": "OFFER", "EntityIdentifier": "offer-1", "CustomerAwsAccountId": ACC,
             "RevenueSharePercent": "30.00", "Status": "ACTIVE", "RevenueAttributionAllocationId": "alloc-x",
             "EffectiveFrom": "2026-12-01"}
    assert codes([row("O1", "70.01")], existing=[offer]) == ["CAP"]
    assert codes([row("O1", "70.00")], existing=[offer]) == []


def test_precheck_cap_does_not_count_entries_the_sheet_sets_inactive():
    old = {"EntityType": "OPPORTUNITY", "EntityIdentifier": "O9", "CustomerAwsAccountId": ACC,
           "RevenueSharePercent": "50.00", "Status": "ACTIVE", "RevenueAttributionAllocationId": "alloc-9",
           "EffectiveFrom": "2026-12-01"}
    gone = row("O9", "0.00", action=UPDATE, allocation_id="alloc-9", inactivate=True)
    assert codes([row("O1", "90.00"), gone], existing=[old]) == []


def test_precheck_month_locked():
    later = datetime(2027, 1, 8, 0, 0, 0, tzinfo=timezone.utc)
    assert codes([row()], now=later) == ["MONTH_LOCKED"]


def test_precheck_month_open_until_the_last_second():
    edge = datetime(2027, 1, 7, 23, 59, 59, tzinfo=timezone.utc)
    assert codes([row()], now=edge) == []


def test_precheck_month_too_old():
    later = datetime(2027, 1, 20, tzinfo=timezone.utc)
    assert codes([row(month="2026-11")], month="2026-11", now=later) == ["MONTH_TOO_OLD"]


def test_precheck_entity_unknown():
    assert codes([row("O404")], known=lambda e: e != "O404") == ["ENTITY_UNKNOWN"]


def test_precheck_not_launched():
    assert codes([row(stage="Committed")]) == ["NOT_LAUNCHED"]


def test_precheck_account_format():
    assert codes([row(acc="1234567890")]) == ["ACCOUNT_FORMAT"]


def test_precheck_percent_format():
    assert "PERCENT_FORMAT" in codes([row(pct="12.345")])
    assert "PERCENT_FORMAT" in codes([row(pct="150.00")])


def test_precheck_duplicate_key():
    assert "DUPLICATE_KEY" in codes([row("O1", "10.00"), row("O1", "10.00")])


def test_precheck_revision_stale():
    assert codes([row()], latest_revision="3", revision_at_build="2") == ["REVISION_STALE"]


def test_precheck_manual_no_note():
    assert codes([row(manual=True, manual_note="")]) == ["MANUAL_NO_NOTE"]
    assert codes([row(manual=True, manual_note="Customer asked for a round number.")]) == []


def test_precheck_needs_split():
    assert codes([row(pct=None, needs_split=True, action=NONE)]) == ["NEEDS_SPLIT"]


def test_findings_say_the_row_and_a_plain_sentence():
    found = precheck.run([row("O7", "100.01")], facts())
    assert found and all(f.message and f.blocking for f in found)
    assert any(f.entity_id == "O7" for f in found)


def test_predict_follows_the_order_the_service_uses():
    rows = [row("O1", "50.00"), row("O404", "10.00"), row("O3", "10.00", stage="Committed")]
    out = precheck.predict(rows, facts(known=lambda e: e != "O404"))
    assert out[("OPPORTUNITY", "O1", ACC)] == "OK"
    assert out[("OPPORTUNITY", "O404", ACC)] == "RESOURCE_NOT_FOUND"
    assert out[("OPPORTUNITY", "O3", ACC)] == "INVALID_VALUE"


def test_predict_locked_and_cap():
    later = datetime(2027, 1, 8, tzinfo=timezone.utc)
    assert set(precheck.predict([row()], facts(now=later)).values()) == {"IMMUTABLE_ALLOCATION"}
    out = precheck.predict([row("O1", "60.00"), row("O2", "40.01")], facts())
    assert out[("OPPORTUNITY", "O1", ACC)] == "OK" and out[("OPPORTUNITY", "O2", ACC)] == "ALLOCATION_CAP_EXCEEDED"


def test_predict_not_sent_for_a_three_decimal_percent_or_update_without_id():
    out = precheck.predict([row("O1", "12.345"), row("O2", "10.00", action=UPDATE)], facts())
    assert set(out.values()) == {"NOT_SENT"}
