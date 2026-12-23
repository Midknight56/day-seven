"""Account numbers inside the agent's text. The raw text stays in the local database. Everything shown is masked."""
import re

import pytest
from fastapi.testclient import TestClient
from pckit.fake import FakeAgent

from day_seven import agent_steps, cli, close, demo, usage
from day_seven.web import markup
from day_seven.web.app import create_app

DEC = "2026-12"
RAW = "444455556666"
MASKED = "4444\u2022\u2022\u2022\u20226666"
TWELVE = re.compile(r"(?<!\d)\d{12}(?!\d)")
HEAD = {"Origin": "http://127.0.0.1:8766"}


def test_markup_masks_a_twelve_digit_run():
    out = str(markup.render(f"Customer account {RAW} is **ready**, ids {RAW}9 stay."))
    assert not TWELVE.search(out) and MASKED in out
    assert RAW + "9" in out            # a 13 digit run is not an account number: it is left alone
    assert "<strong>ready</strong>" in out


def test_markup_masks_inside_lists_links_and_bold():
    out = str(markup.render(f"- **{RAW}**\n- see https://example.com/a/{RAW}/b\n- [{RAW}](https://example.com/{RAW})"))
    assert not TWELVE.search(out)


def test_the_label_text_is_masked_too():
    assert RAW not in agent_steps.labelled(f"Account {RAW}") and MASKED in agent_steps.labelled(f"Account {RAW}")
    assert not TWELVE.search(agent_steps.render_note({"text": f"x {RAW} y"}))


@pytest.fixture
def w(world, now):
    world.now = now
    close.build(world, DEC, usage.TenantCsv(demo.DEMO_DIR / "usage-2026-12.csv"))
    return world


def test_the_page_masks_agent_text_and_keeps_the_raw_text_in_the_database(w):
    w.agent = w.fake.agent([FakeAgent.complete_result(f"Opportunity O1 belongs to account {RAW}.")])
    c = TestClient(create_app(w, port=8766), base_url="http://127.0.0.1:8766")
    assert c.post(f"/close/{DEC}/ask/ready", headers=HEAD).status_code in (200, 303)
    text = c.get(f"/close/{DEC}").text
    assert not TWELVE.search(text) and MASKED in text
    assert RAW in w.db.notes(DEC)[-1]["text"]                    # raw stays local only


def test_an_error_banner_is_masked(w):
    class Broken:
        def send_message(self, *a, **k):
            raise ValueError(f"The account {RAW} was refused")
    w.agent = Broken()
    c = TestClient(create_app(w, port=8766), base_url="http://127.0.0.1:8766")
    r = c.post(f"/close/{DEC}/ask/ready", headers=HEAD)
    assert r.status_code == 502 and not TWELVE.search(r.text) and MASKED in r.text


def test_the_command_output_is_masked(w, capsys):
    w.agent = w.fake.agent([FakeAgent.complete_result(f"Account {RAW} is not linked.")])
    assert cli.main(["ask", DEC, "--step", "ready"], ctx_factory=lambda a: w) == 0
    assert not TWELVE.search(capsys.readouterr().out)


def test_a_command_error_is_masked(w, capsys):
    class Broken:
        def send_message(self, *a, **k):
            raise ValueError(f"The account {RAW} was refused")
    w.agent = Broken()
    assert cli.main(["ask", DEC, "--step", "ready"], ctx_factory=lambda a: w) == 2
    assert not TWELVE.search(capsys.readouterr().err)


def test_no_file_in_git_holds_a_twelve_digit_run_that_is_not_invented():
    import subprocess
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    # every number below is invented: demo accounts, repeated digits, or a counter that starts 0000000, 8000000, 9000000
    allowed = {"123456789012", "210987654321", "345678901234", "456789012345", "567890123456", "678901234567",
               "789012345678", "444455556666"}

    def invented(run: str) -> bool:
        return run in allowed or len(set(run)) == 1 or run.startswith(("0000000", "8000000", "9000000"))

    files = subprocess.run(["git", "ls-files"], cwd=root, capture_output=True, text=True).stdout.split()
    bad = []
    for name in files:
        if name.endswith((".png", ".ico", ".pdf")):
            continue
        content = (root / name).read_text(encoding="utf-8", errors="ignore")
        content = re.sub(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", "", content)  # uuids are not accounts
        for run in TWELVE.findall(content):
            if not invented(run):
                bad.append((name, run[:4] + "..."))
    assert bad == []


def test_grouped_account_numbers_are_masked_and_look_alikes_are_left_alone(w):
    text = (f"Accounts 4444-5555-6666 and 4444 5555 6666 are linked. Opportunity O16579401 on 2026-12-03 "
            f"cost US$1234.56, uuid 123e4567-e89b-12d3-a456-426614174000, card 1234567890123456.")
    out = str(markup.render(text))
    assert "4444-5555-6666" not in out and "4444 5555 6666" not in out and out.count(MASKED) == 2
    for keep in ("O16579401", "2026-12-03", "US$1234.56", "123e4567-e89b-12d3-a456-426614174000", "1234567890123456"):
        assert keep in out, keep
    w.agent = w.fake.agent([FakeAgent.complete_result(text)])
    c = TestClient(create_app(w, port=8766), base_url="http://127.0.0.1:8766")
    c.post(f"/close/{DEC}/ask/ready", headers=HEAD)
    page = c.get(f"/close/{DEC}").text
    assert "4444-5555-6666" not in page and "4444 5555 6666" not in page
    assert "4444-5555-6666" in w.db.notes(DEC)[-1]["text"]          # raw stays only in the local database
