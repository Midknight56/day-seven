"""`dayseven calendar` reads the clock and writes a file. It needs no AWS key."""
from day_seven import cli


def test_calendar_runs_with_no_key(tmp_path, monkeypatch, capsys):
    def no_key(*_a, **_k):
        raise RuntimeError("No AWS key is set")
    monkeypatch.setattr(cli, "make_live", no_key)
    out = tmp_path / "day-seven.ics"
    assert cli.main(["calendar", "--out", str(out)]) == 0
    assert out.read_text(encoding="utf-8").startswith("BEGIN:VCALENDAR")
    assert "No AWS key" not in capsys.readouterr().err


def test_a_command_that_needs_the_service_still_stops_with_no_key(tmp_path, monkeypatch, capsys):
    def no_key(*_a, **_k):
        raise RuntimeError("No AWS key is set")
    monkeypatch.setattr(cli, "make_live", no_key)
    assert cli.main(["receipt", "2026-12"]) == 2
    assert "No AWS key is set" in capsys.readouterr().err
