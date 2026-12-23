import pytest
from pckit.fake import FakeAgent

from day_seven import cli, demo

DEC = "2026-12"
USAGE = str(demo.DEMO_DIR / "usage-2026-12.csv")


@pytest.fixture
def w(world, now):
    world.now = now
    return world


def run(w, *argv):
    return cli.main(list(argv), ctx_factory=lambda args: w)


def test_cli_full_close(w, capsys):
    assert run(w, "build", DEC, "--usage", USAGE) == 0
    assert run(w, "check", DEC) == 0
    assert run(w, "send", DEC) == 0
    assert run(w, "approve", DEC, "--by", "Pat Owner", "--confirm", DEC) == 0
    assert run(w, "file", DEC) == 0
    out = capsys.readouterr().out
    assert "Filed 5, failed 0, missed 0" in out
    assert run(w, "status") == 0 and "filed" in capsys.readouterr().out
    assert run(w, "receipt", DEC) == 0 and "hours before the lock" in capsys.readouterr().out


def test_cli_approve_needs_the_typed_month(w, capsys):
    run(w, "build", DEC, "--usage", USAGE); run(w, "check", DEC); run(w, "send", DEC)
    assert run(w, "approve", DEC, "--by", "Pat", "--confirm", "2027-01") == 2
    assert "type the month" in capsys.readouterr().err


def test_cli_file_before_approval_stops(w, capsys):
    run(w, "build", DEC, "--usage", USAGE)
    assert run(w, "file", DEC) == 2
    assert "approved" in capsys.readouterr().err


def test_cli_reports_no_deal_and_no_usage(w, capsys):
    path = w.settings.data_dir / "u.csv"
    path.write_text("month,customer_aws_account_id,customer_name,amount_usd\n"
                    "2026-12,123456789012,Harbour Loom Textiles (fictional),100.00\n"
                    "2026-12,999999999999,Stray Co (fictional),50.00\n", encoding="utf-8")
    run(w, "build", DEC, "--usage", str(path))
    out = capsys.readouterr().out
    assert "NO_DEAL: Stray Co (fictional)" in out and "NO_USAGE: Northgate Freight (fictional)" in out


def test_cli_sheet_round_trip(w, tmp_path, capsys):
    run(w, "build", DEC, "--usage", USAGE)
    f = str(tmp_path / "c.xlsx")
    assert run(w, "sheet", "export", DEC, f) == 0
    assert run(w, "sheet", "import", DEC, f) == 0
    assert "0 share(s) changed" in capsys.readouterr().out


def test_cli_ask_prints_the_label(w, capsys):
    run(w, "build", DEC, "--usage", USAGE)
    w.agent = w.fake.agent([FakeAgent.complete_result("Not ready: no Marketplace listing.")])
    assert run(w, "ask", DEC, "--step", "ready") == 0
    out = capsys.readouterr().out
    assert "Written by the AWS agent. Check it." in out and "no Marketplace listing" in out


def test_cli_calendar_and_tick(w, tmp_path, capsys):
    assert run(w, "calendar", "--out", str(tmp_path / "d.ics")) == 0
    assert (tmp_path / "d.ics").exists()
    assert run(w, "tick") == 0 and "Nothing to do" in capsys.readouterr().out


def test_cli_init_twice_keeps_one_attribution(w, capsys):
    before = w.attribution_id
    assert run(w, "init", "--name", "Harbour Suite (fictional)") == 0
    assert w.attribution_id == before


def test_cli_cost_explorer_is_off_without_the_flag():
    from day_seven import usage
    with pytest.raises(PermissionError, match="US\\$0.01 for each call"):
        usage.CostExplorer().rows("2026-12")


def test_cli_live_drill_refuses_with_a_plain_sentence(w, capsys, tmp_path):
    for record in w.fake.opportunities.values():
        record["LifeCycle"]["Stage"] = "Prospect"
    assert run(w, "drill", "--live", "--out", str(tmp_path)) == 2
    assert "no Launched opportunity" in capsys.readouterr().err


def test_cli_live_drill_runs_on_the_stand_in(w, capsys, tmp_path):
    assert run(w, "drill", "--live", "--out", str(tmp_path)) == 0
    assert "skipped, each says why" in capsys.readouterr().out


def test_cli_init_can_use_an_existing_attribution_and_makes_nothing(w, capsys):
    from pckit import revenue
    other = revenue.create_attribution(w.settings, "Existing (fictional)", "MULTI_TENANT", client=w.revenue)
    w.db.set_setting("attribution_id", "")
    before = len(w.fake.attributions)
    assert run(w, "init", "--name", "x", "--attribution", other["Id"]) == 0
    assert w.attribution_id == other["Id"] and len(w.fake.attributions) == before
