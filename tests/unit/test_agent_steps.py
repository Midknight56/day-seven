from decimal import Decimal

import pytest

from pckit.fake import FakeAgent

from day_seven import agent_steps, close, demo, usage
from day_seven.context import Pacer

DEC = "2026-12"


@pytest.fixture
def world(world, now):
    world.now = now
    close.build(world, DEC, usage.TenantCsv(demo.DEMO_DIR / "usage-2026-12.csv"))
    return world


def test_ready_stores_the_answer_as_it_is(world):
    answer = "Not yet. There is no Marketplace listing for this account."
    world.agent = world.fake.agent([FakeAgent.complete_result(answer)])
    note = agent_steps.ready(world, DEC)
    assert note["text"] == answer and note["step"] == "ready"
    assert world.db.notes(DEC)[0]["text"] == answer
    assert "Revenue Measurement" in world.agent.calls[0]["content"][0]["text"]
    assert world.agent.calls[0]["catalog"] == "Sandbox"


def test_agent_text_carries_label(world):
    assert agent_steps.labelled("Some text").startswith("Written by the AWS agent. Check it.")
    world.agent = world.fake.agent([FakeAgent.complete_result("Hello")])
    agent_steps.ready(world, DEC)
    assert agent_steps.render_note(world.db.notes(DEC)[0]).startswith("Written by the AWS agent. Check it.")


def test_agent_never_changes_a_row(world):
    before = [(r.key, r.percent, r.action, r.status) for r in world.db.rows(DEC)]
    world.agent = world.fake.agent([FakeAgent.complete_result("O1 is Launched. Everything else is fine.")])
    agent_steps.crosscheck(world, DEC)
    assert [(r.key, r.percent, r.action, r.status) for r in world.db.rows(DEC)] == before


def test_crosscheck_sends_document_or_text(world):
    world.agent = world.fake.agent([FakeAgent.complete_result("ok"), FakeAgent.complete_result("ok")])
    agent_steps.crosscheck(world, DEC)
    blocks = world.agent.calls[0]["content"]
    docs = [b for b in blocks if b["type"] == "document"]
    assert len(docs) == 1 and docs[0]["s3Uri"].endswith(tuple("0123456789abcdef")) and "?versionId=" in docs[0]["s3Uri"]
    assert docs[0]["filename"].endswith(".csv")
    assert "change nothing" in blocks[0]["text"].lower()
    # upload fails: the rows go as text
    world.s3 = type("Broken", (), {"put_object": lambda self, **kw: (_ for _ in ()).throw(RuntimeError("no bucket"))})()
    agent_steps.crosscheck(world, DEC)
    blocks = world.agent.calls[1]["content"]
    assert [b["type"] for b in blocks] == ["text"] and "Harbour Loom" in blocks[0]["text"]


def test_crosscheck_never_sends_full_account_numbers(world):
    import re
    world.agent = world.fake.agent([FakeAgent.complete_result("ok")])
    agent_steps.crosscheck(world, DEC)
    sent = world.fake.s3_objects[-1]["Body"].decode()
    assert not re.search(r"(?<!\d)\d{12}(?!\d)", sent)
    assert "1234\u2022\u2022\u2022\u20229012" in sent


def test_draft_goes_to_approval_store(world):
    world.agent = world.fake.agent([FakeAgent.approval_result("real", "toolu_draft1")])
    before = len(world.fake.opportunities)
    ids = agent_steps.draft_missing(world, DEC, "999999999999", name="Stray Co (fictional)", amount=Decimal("50.00"))
    assert len(ids) == 1
    assert len(world.fake.opportunities) == before  # nothing is created until a person approves
    pending = world.approvals.pending("day-seven")
    assert [p["id"] for p in pending] == ids
    assert pending[0]["subject"].startswith(DEC)


def test_draft_decision_needs_a_name(world):
    world.agent = world.fake.agent([FakeAgent.approval_result("real", "toolu_draft1"),
                                    FakeAgent.complete_result("Rejected. Nothing changed.")])
    (aid,) = agent_steps.draft_missing(world, DEC, "999999999999", name="Stray Co (fictional)", amount=Decimal("50"))
    with pytest.raises(ValueError, match="who"):
        agent_steps.decide_draft(world, aid, "reject", "")
    turn = agent_steps.decide_draft(world, aid, "reject", "Pat Owner")
    assert turn.status == "complete" and world.approvals.get(aid)["state"] == "rejected"


def test_messages_are_paced_35_seconds_apart(world):
    clock = {"t": 0.0}
    waits = []
    world.pacer = Pacer(35, lambda: clock["t"], lambda s: (waits.append(s), clock.__setitem__("t", clock["t"] + s)))
    world.agent = world.fake.agent([FakeAgent.complete_result("a"), FakeAgent.complete_result("b")])
    agent_steps.ready(world, DEC)
    clock["t"] += 10
    agent_steps.ready(world, DEC)
    assert waits == [25.0]


def test_the_draft_request_gives_the_agent_every_fact_it_needs_so_it_has_no_question(world):
    """The real agent first asked for a target close date and what the usage means (25 Dec 2026). The message answers both."""
    world.agent = world.fake.agent([FakeAgent.approval_result("real", "toolu_draft1")])
    agent_steps.draft_missing(world, DEC, "999999999999", name="Stray Co", amount=Decimal("50.00"))
    text = world.agent.calls[0]["content"][0]["text"]
    assert "Do not submit it to AWS" in text and "do not search the web" in text
    assert "Target close date: 2027-01-31." in text                              # the last day of the month after the usage month
    assert "not expected spend" in text and "leave the spend fields empty" in text
