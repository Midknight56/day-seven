"""The second approval point (a draft deal for usage with no deal) can be reached from the page and the command line."""
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pckit.fake import FakeAgent

from day_seven import agent_steps, cli, close, demo, receipts, usage
from day_seven.web.app import create_app

DEC = "2026-12"
PORT = 8766
ORIGIN = {"Origin": f"http://127.0.0.1:{PORT}"}
STRAY = "999999999999"
USAGE = (Path(demo.DEMO_DIR) / "usage-2026-12.csv").read_text(encoding="utf-8") + f"2026-12,{STRAY},Stray Co (fictional),50.00\n"


def draft_request(tool_use_id="toolu_draft1"):
    # the shape the real agent used on 25 Dec 2026: tool "opportunity_creator", fields under payload (docs/recorded/draft-deal-2026-12-25.json)
    request = {"tool_use_id": tool_use_id, "tool_name": "opportunity_creator", "tool_description": "Tool: opportunity_creator",
               "input": {"payload": {"Customer": {"Account": {"CompanyName": "Stray Co", "Industry": "Retail", "WebsiteUrl": "https://example.com",
                                                              "AwsAccountId": STRAY, "Address": {"CountryCode": "US"}}},
                                     "LifeCycle": {"TargetCloseDate": "2027-01-31"}}}}
    return FakeAgent._wrap({"role": "assistant", "status": "requires_approval", "sessionId": "session-1",
                            "content": [{"type": "tool_approval_request", "content": {"text": json.dumps(request)}}]})


def built(world, tmp_path, turns):
    path = tmp_path / "usage-with-stray.csv"
    path.write_text(USAGE, encoding="utf-8")
    close.build(world, DEC, usage.TenantCsv(path))
    world.agent = world.fake.agent(turns)
    return TestClient(create_app(world, port=PORT), base_url=f"http://127.0.0.1:{PORT}")


def text(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


def test_the_row_for_usage_with_no_deal_has_a_button_for_each_customer_that_has_no_deal(world, tmp_path):
    c = built(world, tmp_path, [])
    html = c.get(f"/close/{DEC}").text
    row = re.search(r'<tr[^>]*data-testid="row-no-deal".*?</tr>', html, flags=re.S).group(0)
    body = text(row)
    assert "Stray Co" in body and "9999\u2022\u2022\u2022\u20229999" in body and "50.00" in body
    assert body.count("Ask the agent for a draft deal") == 1                     # one customer, one button; the shared use has none
    assert not re.search(r"(?<!\d)\d{12}(?!\d)", html)


def test_a_close_with_no_stray_customer_has_no_such_button(world):
    demo.seed_scenario(world, "day5")
    world.agent = world.fake.agent([])
    html = TestClient(create_app(world, port=PORT), base_url=f"http://127.0.0.1:{PORT}").get(f"/close/{DEC}").text
    assert "Ask the agent for a draft deal" not in html


def test_the_button_is_off_when_no_agent_is_connected(world, tmp_path):
    c = built(world, tmp_path, [])
    world.agent = None
    html = c.get(f"/close/{DEC}").text
    assert re.search(r'<button[^>]*data-testid="draft-ask"[^>]*\bdisabled\b', html)


def test_asking_shows_the_request_as_a_card_with_the_label_field_by_field_a_name_box_and_three_choices(world, tmp_path):
    c = built(world, tmp_path, [draft_request()])
    reply = c.post(f"/close/{DEC}/draft", data={"customer": agent_steps.customer_key(STRAY)}, headers=ORIGIN, follow_redirects=False)
    assert reply.status_code == 303
    assert len(world.agent.calls) == 1
    html = c.get(f"/close/{DEC}").text
    card = re.search(r'<section[^>]*data-testid="draft-cards".*?</section>', html, flags=re.S).group(0)
    body = text(card)
    assert "Written by the AWS agent. Check it." in body
    assert "Company name" in body and "Stray Co" in body and "Target close date" in body and "2027-01-31" in body       # field by field, in plain words
    assert "9999\u2022\u2022\u2022\u20229999" in body and STRAY not in html                           # the account is masked
    assert 'data-testid="draft-by"' in card
    for choice in ("approve", "reject", "change"):
        assert f'value="{choice}"' in card
    assert 'data-testid="draft-change-text"' in card
    # while the request waits, the same customer cannot be asked again (each ask is an agent message)
    again = c.post(f"/close/{DEC}/draft", data={"customer": agent_steps.customer_key(STRAY)}, headers=ORIGIN)
    assert again.status_code == 400 and len(world.agent.calls) == 1


def test_no_name_no_decision(world, tmp_path):
    c = built(world, tmp_path, [draft_request(), FakeAgent.complete_result("done")])
    c.post(f"/close/{DEC}/draft", data={"customer": agent_steps.customer_key(STRAY)}, headers=ORIGIN)
    (pending,) = world.approvals.pending("day-seven")
    reply = c.post(f"/close/{DEC}/draft/{pending['id']}/decide", data={"decision": "approve", "by": "  "}, headers=ORIGIN)
    assert reply.status_code == 400 and "Say who decided" in text(reply.text)
    assert world.approvals.get(pending["id"])["state"] == "pending" and len(world.agent.calls) == 1


@pytest.mark.parametrize("decision,state,message", [("approve", "approved", ""), ("reject", "rejected", ""), ("change", "overridden", "Use the trading name.")])
def test_each_choice_sends_the_decision_with_the_name_and_is_kept(world, tmp_path, decision, state, message):
    c = built(world, tmp_path, [draft_request(), FakeAgent.complete_result("Understood. I wrote nothing more.")])
    c.post(f"/close/{DEC}/draft", data={"customer": agent_steps.customer_key(STRAY)}, headers=ORIGIN)
    (pending,) = world.approvals.pending("day-seven")
    form = {"decision": decision, "by": "Pat Owner", "message": message}
    reply = c.post(f"/close/{DEC}/draft/{pending['id']}/decide", data=form, headers=ORIGIN, follow_redirects=False)
    assert reply.status_code == 303
    row = world.approvals.get(pending["id"])
    assert row["state"] == state and row["decided_by"] == "Pat Owner" and row["decided_utc"]
    block = world.agent.calls[-1]["content"][0]
    assert block["type"] == "tool_approval_response" and block["toolUseId"] == "toolu_draft1"
    assert block["decision"] == ("override" if decision == "change" else decision)
    html = c.get(f"/close/{DEC}").text
    assert "Pat Owner" in html and "Written by the AWS agent. Check it." in html and "Understood" in html


def test_a_change_needs_its_line_of_text(world, tmp_path):
    c = built(world, tmp_path, [draft_request(), FakeAgent.complete_result("x")])
    c.post(f"/close/{DEC}/draft", data={"customer": agent_steps.customer_key(STRAY)}, headers=ORIGIN)
    (pending,) = world.approvals.pending("day-seven")
    reply = c.post(f"/close/{DEC}/draft/{pending['id']}/decide", data={"decision": "change", "by": "Pat Owner", "message": ""}, headers=ORIGIN)
    assert reply.status_code == 400 and world.approvals.get(pending["id"])["state"] == "pending"


def test_the_routes_refuse_a_wrong_account_no_agent_a_wrong_origin_and_a_wrong_decision(world, tmp_path):
    c = built(world, tmp_path, [draft_request()])
    assert c.post(f"/close/{DEC}/draft", data={"customer": agent_steps.customer_key("123456789012")}, headers=ORIGIN).status_code == 400      # that customer has a deal
    assert c.post(f"/close/{DEC}/draft", data={"customer": agent_steps.customer_key(STRAY)}).status_code == 403
    world.agent = None
    assert c.post(f"/close/{DEC}/draft", data={"customer": agent_steps.customer_key(STRAY)}, headers=ORIGIN).status_code == 400
    world.agent = world.fake.agent([draft_request()])
    c.post(f"/close/{DEC}/draft", data={"customer": agent_steps.customer_key(STRAY)}, headers=ORIGIN)
    (pending,) = world.approvals.pending("day-seven")
    assert c.post(f"/close/{DEC}/draft/{pending['id']}/decide", data={"decision": "maybe", "by": "Pat"}, headers=ORIGIN).status_code == 400
    assert c.post(f"/close/{DEC}/draft/nope/decide", data={"decision": "approve", "by": "Pat"}, headers=ORIGIN).status_code == 404


def test_the_receipt_holds_the_decision_the_name_and_the_time(world, tmp_path):
    c = built(world, tmp_path, [draft_request(), FakeAgent.complete_result("ok")])
    c.post(f"/close/{DEC}/draft", data={"customer": agent_steps.customer_key(STRAY)}, headers=ORIGIN)
    (pending,) = world.approvals.pending("day-seven")
    c.post(f"/close/{DEC}/draft/{pending['id']}/decide", data={"decision": "approve", "by": "Pat Owner"}, headers=ORIGIN)
    from day_seven import filing          # the receipt exists once the close is filed
    close.check(world, DEC)
    close.send(world, DEC); close.approve(world, DEC, "Pat Owner", DEC); filing.file(world, DEC)
    html = c.get(f"/receipt/{DEC}").text
    body = text(html)
    assert "Draft deals" in body and "Stray Co" in body and "approved" in body and "Pat Owner" in body
    assert "9999\u2022\u2022\u2022\u20229999" in body and STRAY not in html
    data = receipts.receipt(world.db, DEC, drafts=agent_steps.drafts(world, DEC))
    assert data["drafts"][0]["state"] == "approved" and data["drafts"][0]["decided_by"] == "Pat Owner" and data["drafts"][0]["decided_utc"]
    assert "Pat Owner" in receipts.render_text(data)


def test_the_command_line_twins(world, tmp_path, capsys):
    path = tmp_path / "usage-with-stray.csv"
    path.write_text(USAGE, encoding="utf-8")
    close.build(world, DEC, usage.TenantCsv(path))
    world.agent = world.fake.agent([draft_request(), FakeAgent.complete_result("Understood.")])
    factory = lambda args: world
    assert cli.main(["draft", DEC, STRAY], ctx_factory=factory) == 0
    out = capsys.readouterr().out
    (pending,) = world.approvals.pending("day-seven")
    assert pending["id"] in out and "Written by the AWS agent. Check it." in out and "CompanyName" in out and STRAY not in out
    assert cli.main(["decide", pending["id"], "approve", "--by", ""], ctx_factory=factory) == 2          # no name, no decision
    assert world.approvals.get(pending["id"])["state"] == "pending"
    assert cli.main(["decide", pending["id"], "approve", "--by", "Pat Owner"], ctx_factory=factory) == 0
    assert "approved" in capsys.readouterr().out and world.approvals.get(pending["id"])["decided_by"] == "Pat Owner"


def test_the_customer_key_cannot_be_found_again_by_trying_every_account_number():
    """A plain hash of a 12 digit number can be run backwards by trying all of them. The key mixes in a secret made when the app starts."""
    import hashlib
    key = agent_steps.customer_key(STRAY)
    assert key == agent_steps.customer_key(STRAY)                                  # the same during one run
    assert key != hashlib.sha256(STRAY.encode()).hexdigest()[:10]                  # not the plain hash
    assert key != agent_steps.customer_key("900000000001")
    assert not re.search(r"\d{12}", key)


def test_the_facts_only_a_person_knows_go_into_the_request_so_the_agent_has_no_question(world, tmp_path):
    """The real agent (25 Dec 2026) needs the industry, the website and the country of a new customer. A person types them."""
    c = built(world, tmp_path, [draft_request()])
    form = {"customer": agent_steps.customer_key(STRAY), "industry": "Retail", "website": "https://example.com", "country": "us"}
    assert c.post(f"/close/{DEC}/draft", data=form, headers=ORIGIN, follow_redirects=False).status_code == 303
    sent = world.agent.calls[0]["content"][0]["text"]
    assert "Industry: Retail." in sent and "Website: https://example.com." in sent and "Country code: US." in sent


def test_the_ask_form_has_the_three_boxes_and_the_command_line_has_the_three_options(world, tmp_path, capsys):
    c = built(world, tmp_path, [draft_request()])
    html = c.get(f"/close/{DEC}").text
    for field in ("draft-industry", "draft-website", "draft-country"):
        assert f'data-testid="{field}"' in html
    world.agent = world.fake.agent([draft_request()])
    assert cli.main(["draft", DEC, STRAY, "--industry", "Retail", "--website", "https://example.com", "--country", "US"], ctx_factory=lambda a: world) == 0
    assert "Country code: US." in world.agent.calls[0]["content"][0]["text"]


def request_with_an_unknown_field():
    inner = json.loads(draft_request()["content"][0]["text"])
    request = json.loads(inner["content"][0]["content"]["text"])
    request["input"]["payload"]["Zzz"] = {"Odd": "kept as the agent sent it"}
    request["input"]["payload"]["Project"] = {"Title": "Stray Co on Harbour Suite", "CustomerBusinessProblem": "Usage with no deal."}
    inner["content"][0]["content"]["text"] = json.dumps(request)
    return FakeAgent._wrap(inner)


def test_the_card_names_the_fields_in_plain_words_and_keeps_a_path_it_does_not_know(world, tmp_path):
    c = built(world, tmp_path, [request_with_an_unknown_field()])
    c.post(f"/close/{DEC}/draft", data={"customer": agent_steps.customer_key(STRAY)}, headers=ORIGIN)
    html = c.get(f"/close/{DEC}").text
    card = text(re.search(r'<section[^>]*data-testid="draft-cards".*?</section>', html, flags=re.S).group(0))
    for plain in ("Company name", "Industry", "Website", "AWS account", "Country code", "Target close date", "Deal title", "Business problem"):
        assert plain in card, plain
    assert "payload /" not in card and "CompanyName" not in card and "CountryCode" not in card
    assert "Zzz / Odd" in card and "kept as the agent sent it" in card                     # an unknown path stays as sent, without "payload /"
    assert "Stray Co on Harbour Suite" in card                                               # a value is never changed
    assert "payload / Customer / Account / CompanyName" in "".join(f"{p}" for p, _ in agent_steps.drafts(world, DEC)[0]["fields"])    # the command line and the receipt keep the paths


def test_while_a_draft_waits_the_row_shows_one_line_and_after_a_rejection_the_form_is_back(world, tmp_path):
    c = built(world, tmp_path, [draft_request(), FakeAgent.complete_result("Understood. Nothing was written.")])
    key = agent_steps.customer_key(STRAY)
    before = c.get(f"/close/{DEC}").text
    assert 'data-testid="draft-industry"' in before and 'data-testid="draft-ask"' in before
    c.post(f"/close/{DEC}/draft", data={"customer": key}, headers=ORIGIN)
    waiting = c.get(f"/close/{DEC}").text
    row = text(re.search(r'<tr[^>]*data-testid="row-no-deal".*?</tr>', waiting, flags=re.S).group(0))
    assert "A draft waits for your decision below." in row
    assert 'href="#drafts"' in waiting
    assert 'data-testid="draft-industry"' not in waiting and 'data-testid="draft-ask"' not in waiting
    (pending,) = world.approvals.pending("day-seven")
    c.post(f"/close/{DEC}/draft/{pending['id']}/decide", data={"decision": "reject", "by": "Pat Owner"}, headers=ORIGIN)
    after = c.get(f"/close/{DEC}").text
    assert 'data-testid="draft-industry"' in after and 'data-testid="draft-ask"' in after
    assert "A draft waits for your decision below." not in after


# ---- a second deal for the same customer must never be made

def with_a_deal_at(world, tmp_path, stage, account=STRAY, review=None, drop_account=False, name="Stray Co (fictional)"):
    record_id = demo.add_deal(world, name, account, stage)
    record = world.fake.opportunities[record_id]
    if review:
        record["LifeCycle"]["ReviewStatus"] = review
    if drop_account:
        record["Customer"]["Account"].pop("AwsAccountId", None)
    c = built(world, tmp_path, [draft_request()])
    return c, record_id


@pytest.mark.parametrize("stage", ["Prospect", "Qualified", "Technical Validation", "Business Validation"])
def test_a_customer_with_an_open_deal_in_any_stage_is_not_asked_for_again(world, tmp_path, stage):
    c, record_id = with_a_deal_at(world, tmp_path, stage)
    reply = c.post(f"/close/{DEC}/draft", data={"customer": agent_steps.customer_key(STRAY)}, headers=ORIGIN)
    assert reply.status_code == 400 and world.agent.calls == []                      # no agent message at all
    body = text(reply.text)
    assert f"Stray Co already has a deal: {record_id}, stage {stage}. A share needs a Launched or Committed deal. Move that one, or close it first." in body.replace("(fictional) ", "")


def test_the_draft_of_last_month_that_still_waits_to_be_submitted_counts_as_a_deal(world, tmp_path):
    c, record_id = with_a_deal_at(world, tmp_path, "Prospect", review="Pending Submission")
    reply = c.post(f"/close/{DEC}/draft", data={"customer": agent_steps.customer_key(STRAY)}, headers=ORIGIN)
    assert reply.status_code == 400 and world.agent.calls == [] and record_id in reply.text


def test_a_deal_that_is_closed_lost_does_not_stop_a_new_draft(world, tmp_path):
    c, _ = with_a_deal_at(world, tmp_path, "Closed Lost")
    assert c.post(f"/close/{DEC}/draft", data={"customer": agent_steps.customer_key(STRAY)}, headers=ORIGIN, follow_redirects=False).status_code == 303
    assert len(world.agent.calls) == 1


def test_a_record_with_no_account_is_compared_by_company_name_and_another_account_is_another_customer(world, tmp_path):
    c, record_id = with_a_deal_at(world, tmp_path, "Qualified", drop_account=True)
    assert c.post(f"/close/{DEC}/draft", data={"customer": agent_steps.customer_key(STRAY)}, headers=ORIGIN).status_code == 400
    assert world.agent.calls == []
    world.fake.opportunities[record_id]["Customer"]["Account"]["AwsAccountId"] = "900000000002"   # the same name on another account
    assert c.post(f"/close/{DEC}/draft", data={"customer": agent_steps.customer_key(STRAY)}, headers=ORIGIN, follow_redirects=False).status_code == 303
    assert len(world.agent.calls) == 1


def test_the_command_line_stops_the_same_way_and_sends_no_message(world, tmp_path, capsys):
    path = tmp_path / "usage-with-stray.csv"
    path.write_text(USAGE, encoding="utf-8")
    record_id = demo.add_deal(world, "Stray Co (fictional)", STRAY, "Technical Validation")
    close.build(world, DEC, usage.TenantCsv(path))
    world.agent = world.fake.agent([draft_request()])
    assert cli.main(["draft", DEC, STRAY], ctx_factory=lambda a: world) == 2
    assert world.agent.calls == []
    assert f"already has a deal: {record_id}, stage Technical Validation" in capsys.readouterr().err


def test_a_decision_for_a_draft_of_another_month_is_not_found(world, tmp_path):
    c = built(world, tmp_path, [draft_request(), FakeAgent.complete_result("x")])
    close.build(world, "2027-01", usage.TenantCsv(demo.DEMO_DIR / "usage-2027-01.csv"))
    c.post(f"/close/{DEC}/draft", data={"customer": agent_steps.customer_key(STRAY)}, headers=ORIGIN)
    (pending,) = world.approvals.pending("day-seven")
    wrong = c.post(f"/close/2027-01/draft/{pending['id']}/decide", data={"decision": "approve", "by": "Pat Owner"}, headers=ORIGIN)
    assert wrong.status_code == 404
    assert world.approvals.get(pending["id"])["state"] == "pending" and len(world.agent.calls) == 1
    right = c.post(f"/close/{DEC}/draft/{pending['id']}/decide", data={"decision": "approve", "by": "Pat Owner"}, headers=ORIGIN, follow_redirects=False)
    assert right.status_code == 303
