import uuid

import pytest

from day_seven import demo, retire


def make(w, name, identifier, stage="Prospect", review="Pending Submission", via="ctx"):
    client = w.selling if via == "ctx" else w.fake.client("partnercentral-selling")   # "other" is another tool's client
    created = client.create_opportunity(
        Catalog="Sandbox", ClientToken=str(uuid.uuid4()), PartnerOpportunityIdentifier=identifier,
        Customer={"Account": {"CompanyName": name, "AwsAccountId": "123456789012", "Address": {"CountryCode": "US"}}},
        Project={"Title": name}, LifeCycle={"Stage": stage, "ReviewStatus": review})
    return created["Id"]


def stage(w, oid):
    return w.fake.opportunities[oid]["LifeCycle"]["Stage"]


def test_records_made_inside_the_block_are_retired_with_a_reason(world):
    with retire.retiring(world) as scope:
        mine = make(world, "Temp one (fictional)", "tmp:one")
        also = make(world, "Temp two (fictional)", "tmp:two")
    assert stage(world, mine) == stage(world, also) == "Closed Lost"
    assert world.fake.opportunities[mine]["LifeCycle"]["ClosedLostReason"] == "Other"
    assert sorted(r["id"] for r in scope.retired if r["closed"]) == sorted([mine, also])


def test_a_record_that_was_there_before_is_never_touched(world):
    before = make(world, "Old (fictional)", "old:one", review="Approved")
    snapshot = dict(world.fake.opportunities[before]["LifeCycle"])
    with retire.retiring(world):
        make(world, "Temp (fictional)", "tmp:one")
    assert world.fake.opportunities[before]["LifeCycle"] == snapshot


def test_the_seed_set_is_never_touched(world):
    with retire.retiring(world) as scope:
        seed = make(world, "Seeded (fictional)", "sbw:week-of-pipeline:op01")   # even if this run made it
        temp = make(world, "Temp (fictional)", "tmp:one")
    assert stage(world, seed) == "Prospect" and stage(world, temp) == "Closed Lost"
    assert [r["id"] for r in scope.retired] == [temp] and scope.skipped == [seed]


def test_a_record_another_tool_makes_at_the_same_time_is_never_touched(world):
    with retire.retiring(world) as scope:
        other = make(world, "Other tool (fictional)", "other:one", via="other")
        mine = make(world, "Mine (fictional)", "tmp:one")
    assert stage(world, other) == "Prospect" and stage(world, mine) == "Closed Lost"
    assert scope.made == [mine]


def test_the_scope_reads_nothing_and_puts_the_client_back(world):
    original = world.selling
    with retire.retiring(world):
        assert world.selling is not original
    assert world.selling is original


def test_the_existing_demo_deals_are_never_touched(world):
    deals_before = {oid: dict(r["LifeCycle"]) for oid, r in world.fake.opportunities.items()}
    with retire.retiring(world):
        make(world, "Temp (fictional)", "tmp:one")
    for oid, life in deals_before.items():
        assert world.fake.opportunities[oid]["LifeCycle"] == life


def test_an_error_inside_the_block_still_retires(world):
    with pytest.raises(RuntimeError):
        with retire.retiring(world):
            oid = make(world, "Temp (fictional)", "tmp:one")
            raise RuntimeError("the live run broke")
    assert stage(world, oid) == "Closed Lost"


def test_one_failure_does_not_stop_the_others(world):
    with retire.retiring(world) as scope:
        a = make(world, "A (fictional)", "tmp:a")
        b = make(world, "B (fictional)", "tmp:b")
        world.fake.opportunities[a]["LifeCycle"]["Stage"] = "Launched"   # the service will refuse to move this one
    results = {r["id"]: r for r in scope.retired}
    assert stage(world, b) == "Closed Lost" and results[b]["closed"]
    assert a in results      # reported, not hidden


def test_a_block_that_makes_nothing_writes_nothing(world):
    writes = []
    real = world.selling.update_opportunity
    world.selling.update_opportunity = lambda **kw: (writes.append(kw), real(**kw))[1]
    with retire.retiring(world) as scope:
        pass
    assert writes == [] and scope.retired == []


def test_the_live_tools_use_the_retire_scope():
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    for name in ("tools/live_smoke.py", "tools/live_pictures.py"):
        assert "retire.retiring" in (root / name).read_text(encoding="utf-8"), name
    assert "retire.retiring" in (root / "src/day_seven/cli.py").read_text(encoding="utf-8")
