import re
import pytest
from fastapi.testclient import TestClient

from day_seven import close, demo, usage
from day_seven.web.app import create_app

DEC = "2026-12"
PORT = 8766


@pytest.fixture
def app_world(world, now):
    world.now = now
    return world


def client(w):
    return TestClient(create_app(w, port=PORT), base_url=f"http://127.0.0.1:{PORT}")


def ready_to_approve(w):
    close.build(w, DEC, usage.TenantCsv(demo.DEMO_DIR / "usage-2026-12.csv"))
    close.check(w, DEC); close.send(w, DEC)


def test_host_guard_refuses_other_host(app_world):
    c = TestClient(create_app(app_world, port=PORT), base_url="http://evil.example:8766")
    assert c.get("/").status_code == 400
    assert client(app_world).get("/").status_code == 200
    ok = TestClient(create_app(app_world, port=PORT), base_url=f"http://localhost:{PORT}")
    assert ok.get("/").status_code == 200


def test_post_needs_same_origin(app_world):
    ready_to_approve(app_world)
    c = client(app_world)
    data = {"approver": "Pat", "confirm_month": DEC}
    assert c.post(f"/close/{DEC}/approve", data=data).status_code == 403
    assert c.post(f"/close/{DEC}/approve", data=data, headers={"Origin": "http://evil.example"}).status_code == 403
    assert app_world.db.get_close(DEC)["state"] == "awaiting_approval"
    r = c.post(f"/close/{DEC}/approve", data=data, headers={"Origin": f"http://127.0.0.1:{PORT}"}, follow_redirects=False)
    assert r.status_code == 303 and app_world.db.get_close(DEC)["state"] == "approved"


def test_approve_with_wrong_month_shows_an_error(app_world):
    ready_to_approve(app_world)
    r = client(app_world).post(f"/close/{DEC}/approve", data={"approver": "Pat", "confirm_month": "nope"},
                               headers={"Origin": f"http://127.0.0.1:{PORT}"})
    assert r.status_code == 400 and "type the month" in r.text
    assert app_world.db.get_close(DEC)["state"] == "awaiting_approval"


def test_page_masks_accounts_and_labels_agent_text(app_world):
    ready_to_approve(app_world)
    app_world.db.add_note(DEC, "ready", "2026-12-03T12:00:00+00:00", "s", "Not yet.")
    import re
    text = client(app_world).get(f"/close/{DEC}").text
    assert not re.search(r"(?<!\d)\d{12}(?!\d)", text)
    assert "1234\u2022\u2022\u2022\u20229012" in text or "1234&#8226;" in text or "1234••••9012" in text
    assert "Written by the AWS agent. Check it." in text


def test_empty_states(app_world):
    c = client(app_world)
    assert "No close yet" in c.get("/").text
    r = c.get(f"/close/{DEC}")
    assert r.status_code == 404 and "no close for" in r.text.lower()
    assert "has not run" in TestClient(create_app(app_world, port=PORT, drill_results=app_world.settings.data_dir / "none.json"),
                                       base_url=f"http://127.0.0.1:{PORT}").get("/drill").text
    assert c.get("/receipt/2026-12").status_code == 200


# ---- the AWS agent panel
from pckit.fake import FakeAgent

HEAD = {"Origin": f"http://127.0.0.1:{PORT}"}


def test_agent_panel_is_always_on_the_card_with_an_honest_empty_state(app_world):
    close.build(app_world, DEC, usage.TenantCsv(demo.DEMO_DIR / "usage-2026-12.csv"))
    text = client(app_world).get(f"/close/{DEC}").text
    assert 'data-testid="agent-panel"' in text and "AWS agent" in text
    assert text.count("has not been asked yet") == 2
    assert 'data-testid="ask-ready"' in text and 'data-testid="ask-crosscheck"' in text


def test_agent_buttons_are_off_with_a_reason_when_no_agent_is_connected(app_world):
    close.build(app_world, DEC, usage.TenantCsv(demo.DEMO_DIR / "usage-2026-12.csv"))
    app_world.agent = None
    text = client(app_world).get(f"/close/{DEC}").text
    assert "No agent is connected" in text
    r = client(app_world).post(f"/close/{DEC}/ask/ready", headers=HEAD)
    assert r.status_code == 400 and "No agent is connected" in r.text


def test_ask_ready_and_crosscheck_show_label_text_and_time(app_world):
    close.build(app_world, DEC, usage.TenantCsv(demo.DEMO_DIR / "usage-2026-12.csv"))
    app_world.agent = app_world.fake.agent([FakeAgent.complete_result("Not ready: no Marketplace listing."),
                                            FakeAgent.complete_result("O1 is Launched.")])
    c = client(app_world)
    assert c.post(f"/close/{DEC}/ask/ready", headers=HEAD, follow_redirects=False).status_code == 303
    assert c.post(f"/close/{DEC}/ask/crosscheck", headers=HEAD, follow_redirects=False).status_code == 303
    text = c.get(f"/close/{DEC}").text
    assert text.count("Written by the AWS agent. Check it.") == 2
    assert "Not ready: no Marketplace listing." in text and "O1 is Launched." in text
    assert "has not been asked yet" not in text
    assert "2026-12-03 12:00 UTC" in text   # the time of each answer


def test_ask_failure_shows_an_error_and_keeps_the_page(app_world):
    close.build(app_world, DEC, usage.TenantCsv(demo.DEMO_DIR / "usage-2026-12.csv"))
    app_world.agent = app_world.fake.agent([])  # the stand in has no turn left: the call fails
    r = client(app_world).post(f"/close/{DEC}/ask/ready", headers=HEAD)
    assert r.status_code == 502 and "The agent did not answer" in r.text
    assert 'data-testid="agent-panel"' in r.text


def test_ask_needs_same_origin_and_a_known_step(app_world):
    close.build(app_world, DEC, usage.TenantCsv(demo.DEMO_DIR / "usage-2026-12.csv"))
    c = client(app_world)
    assert c.post(f"/close/{DEC}/ask/ready").status_code == 403
    assert c.post(f"/close/{DEC}/ask/delete", headers=HEAD).status_code == 404


# ---- part 3: no command line on the pages, real buttons, safe agent text
def test_agent_text_with_a_script_tag_is_escaped_on_the_page(app_world):
    close.build(app_world, DEC, usage.TenantCsv(demo.DEMO_DIR / "usage-2026-12.csv"))
    app_world.db.add_note(DEC, "ready", "2027-01-05T09:00:00+00:00", "s", "**Hi** <script>alert(1)</script>\n- a\n- b")
    text = client(app_world).get(f"/close/{DEC}").text
    assert "<script>alert" not in text and "&lt;script&gt;alert(1)&lt;/script&gt;" in text
    assert "<strong>Hi</strong>" in text and "<li>a</li>" in text


def test_check_button_runs_the_same_check_as_the_command(app_world):
    close.build(app_world, DEC, usage.TenantCsv(demo.DEMO_DIR / "usage-2026-12.csv"))
    c = client(app_world)
    assert 'data-testid="check-button"' in c.get(f"/close/{DEC}").text
    assert c.post(f"/close/{DEC}/check").status_code == 403           # same origin only
    r = c.post(f"/close/{DEC}/check", headers=HEAD, follow_redirects=False)
    assert r.status_code == 303 and app_world.db.get_close(DEC)["state"] == "checked"


def test_send_button_needs_a_checked_close(app_world):
    close.build(app_world, DEC, usage.TenantCsv(demo.DEMO_DIR / "usage-2026-12.csv"))
    c = client(app_world)
    page_text = c.get(f"/close/{DEC}").text
    assert re.search(r'data-testid="send-button"[^>]*disabled', page_text)
    r = c.post(f"/close/{DEC}/send", headers=HEAD)
    assert r.status_code == 400 and "needs: checked" in r.text
    assert app_world.db.get_close(DEC)["state"] == "sheet_built"
    c.post(f"/close/{DEC}/check", headers=HEAD)
    assert c.post(f"/close/{DEC}/send", headers=HEAD, follow_redirects=False).status_code == 303
    assert app_world.db.get_close(DEC)["state"] == "awaiting_approval"


def test_a_blocking_finding_keeps_send_off_on_the_page(app_world, tmp_path):
    import openpyxl
    from day_seven import sheet
    close.build(app_world, DEC, usage.TenantCsv(demo.DEMO_DIR / "usage-2026-12.csv"))
    path = tmp_path / "c.xlsx"
    sheet.export(app_world.db, DEC, path)
    wb = openpyxl.load_workbook(path); ws = wb["Close"]; ws.cell(2, 6).value = "99.00"; ws.cell(2, 10).value = "x"; wb.save(path)
    close.import_sheet(app_world, DEC, path)
    c = client(app_world)
    c.post(f"/close/{DEC}/check", headers=HEAD)
    text = c.get(f"/close/{DEC}").text
    assert "finding-CAP" in text and re.search(r'data-testid="send-button"[^>]*disabled', text)
    assert c.post(f"/close/{DEC}/send", headers=HEAD).status_code == 400


def test_no_page_tells_a_person_to_use_the_command_line(app_world):
    close.build(app_world, DEC, usage.TenantCsv(demo.DEMO_DIR / "usage-2026-12.csv"))
    c = client(app_world)
    for path in ("/", f"/close/{DEC}", f"/receipt/{DEC}", "/drill", "/close/2025-01"):
        text = c.get(path).text.lower()
        assert "dayseven " not in text and "run:" not in text and "<code>" not in text, path
    empty = TestClient(create_app(app_world, port=PORT, drill_results=app_world.settings.data_dir / "no.json"),
                       base_url=f"http://127.0.0.1:{PORT}")
    assert "dayseven" not in empty.get("/drill").text.lower()


def test_build_from_the_page_takes_an_uploaded_usage_file(app_world):
    c = client(app_world)
    data = (demo.DEMO_DIR / "usage-2026-12.csv").read_bytes()
    r = c.post("/build", headers=HEAD, data={"month": DEC, "kind": "tenant"}, files={"usage": ("u.csv", data, "text/csv")},
               follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == f"/close/{DEC}"
    assert app_world.db.get_close(DEC)["state"] == "sheet_built" and len(app_world.db.rows(DEC)) == 5


def test_build_from_the_page_shows_a_clear_error_for_a_bad_file(app_world):
    c = client(app_world)
    r = c.post("/build", headers=HEAD, data={"month": DEC, "kind": "tenant"}, files={"usage": ("u.csv", b"a,b\n1,2\n", "text/csv")})
    assert r.status_code == 400 and "header must be exactly" in r.text
    r = c.post("/build", headers=HEAD, data={"month": "nope", "kind": "tenant"}, files={"usage": ("u.csv", b"x", "text/csv")})
    assert r.status_code == 400 and "month looks like" in r.text.lower()
    assert c.post("/build", data={"month": DEC, "kind": "tenant"}, files={"usage": ("u.csv", b"x", "text/csv")}).status_code == 403


def test_an_empty_close_explains_itself_in_one_sentence(app_world):
    for record in app_world.fake.opportunities.values():
        record["LifeCycle"]["Stage"] = "Prospect"
    close.build(app_world, DEC, usage.TenantCsv(demo.DEMO_DIR / "usage-2026-12.csv"))
    text = client(app_world).get(f"/close/{DEC}").text
    assert ("No Launched or Committed deals exist yet, so there is nothing to share out. "
            "The 5 usage lines wait for a deal.") in text
    assert "This close has no rows." not in text


def test_drill_page_shows_live_skips_errors_and_misses_apart(app_world, tmp_path):
    import json
    base = {"ran_utc": "x", "ran_on": "kit stand in", "run_live": False, "cases": 0, "matched": 0, "missed": 0, "results": []}
    (tmp_path / "results.json").write_text(json.dumps(base), encoding="utf-8")
    live = {"ran": 3, "skipped": 1, "matched": 1, "missed": 1, "results": [
        {"case": "a", "title": "Matched case", "match": True, "predicted_verdict": "OK", "actual_verdict": "OK", "run_live": True},
        {"case": "b", "title": "Missed case", "match": False, "predicted_verdict": "OK", "actual_verdict": "INVALID_VALUE", "run_live": True},
        {"case": "c", "title": "Broken case", "match": None, "error": "RuntimeError: the network dropped 444455556666", "run_live": True},
        {"case": "d", "title": "Skipped case", "skipped": "needs 251 Launched opportunities, the Sandbox has 5", "match": None, "run_live": False}]}
    (tmp_path / "results-live.json").write_text(json.dumps(live), encoding="utf-8")
    c = TestClient(create_app(app_world, port=PORT, drill_results=tmp_path / "results.json"), base_url=f"http://127.0.0.1:{PORT}")
    text = c.get("/drill").text
    assert "Skipped: needs 251 Launched opportunities" in text
    assert "Stopped with an error and cleaned up" in text and "444455556666" not in text
    assert text.count(">miss<") == 1 and text.count(">match<") == 1      # the errored and skipped cases are not misses
