"""No saved file under docs/ or demo/ holds a real person or a real number. The test knows the shape of what must not be there, not a name."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FOLDERS = ("docs", "demo", "drill")
SKIP = {".png", ".ico", ".pdf", ".woff2", ".jpg", ".mp4"}
PERSON_KEYS = {"firstname", "lastname", "email", "phone", "phonenumber", "emailaddress"}
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})")      # a pip pin such as name@v0.2.1 has no top level name
PHONE = re.compile(r"(?<![\d.])(?:\+\d[\d ()-]{8,}\d|\(\d{3}\)\s?\d{3}[-. ]\d{4}|\d{3}[-. ]\d{3}[-. ]\d{4})(?!\d)")
TWELVE = re.compile(r"(?<!\d)\d{12}(?!\d)")
UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
ALLOWED_12 = {"123456789012", "210987654321", "345678901234", "456789012345", "567890123456", "678901234567", "789012345678", "444455556666"}


def files():
    for folder in FOLDERS:
        for path in sorted((ROOT / folder).rglob("*")):
            if path.is_file() and path.suffix.lower() not in SKIP:
                yield path


def invented(run: str) -> bool:
    return run in ALLOWED_12 or len(set(run)) == 1 or run.startswith(("0000000", "8000000", "9000000"))


def person_fields(node, where=""):
    """Every field of a saved JSON record that is named like a person's data and holds a value that is not the removal mark."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key.lower() in PERSON_KEYS and isinstance(value, str) and value.strip() and value != "[removed]":
                yield f"{where}/{key}"
            yield from person_fields(value, f"{where}/{key}")
    elif isinstance(node, list):
        for i, value in enumerate(node):
            yield from person_fields(value, f"{where}[{i}]")


def test_the_scan_sees_the_saved_files():
    names = [p.name for p in files()]
    assert "draft-deal-2026-12-25.json" in names and "usage-2026-12.csv" in names and len(names) > 10
    assert "ready-check-2026-12-22.json" in names and "cross-check-2026-12-22.json" in names


def test_the_two_saved_agent_answers_say_what_is_covered_and_keep_the_agents_words():
    cover = "[our company name, covered]"
    for name, start, times in (("ready-check-2026-12-22.json", "is not ready for AWS Revenue Measurement", 1), ("cross-check-2026-12-22.json", "The attached file has only a header row", 0)):
        record = json.loads((ROOT / "docs" / "recorded" / name).read_text(encoding="utf-8"))
        assert record["covered"] and "covered" in record["covered"][0]
        assert start in record["agent_text"]
        assert record["agent_text"].count(cover) == times, name
        assert record["asked"] and record["answer_saved_utc"].startswith("2026-12-22T05:3")


def test_no_saved_json_record_holds_a_first_name_a_last_name_an_email_or_a_phone_that_is_not_removed():
    found = []
    for path in files():
        if path.suffix.lower() == ".json":
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except ValueError:
                continue
            found += [f"{path.relative_to(ROOT)}{where}" for where in person_fields(data)]
    assert found == [], found


def test_no_saved_file_holds_an_email_outside_example_com_a_phone_number_or_an_unmasked_account_number():
    bad = []
    for path in files():
        text = UUID.sub("", path.read_text(encoding="utf-8", errors="ignore"))
        name = str(path.relative_to(ROOT)).replace("\\", "/")
        bad += [(name, "email") for m in EMAIL.finditer(text) if not m.group(1).lower().endswith("example.com")]
        bad += [(name, "phone") for _ in PHONE.finditer(text)]
        bad += [(name, "account " + run[:4] + "...") for run in TWELVE.findall(text) if not invented(run)]
    assert bad == [], bad


def test_the_scan_can_fail():
    """The three checks find what they are made to find (shapes made up here: no real person)."""
    assert list(person_fields({"OpportunityTeam": [{"FirstName": "Zed", "LastName": "Zork", "Email": "z@zork.test"}]}))
    assert not list(person_fields({"OpportunityTeam": [{"FirstName": "[removed]", "LastName": "[removed]", "Email": "[removed]"}]}))
    assert EMAIL.search("write to someone@somewhere.test") and EMAIL.search("write to someone@example.com").group(1) == "example.com"
    assert not EMAIL.search("sandbox-window@v0.2.1")
    assert PHONE.search("call +1 902 555 0100 now") and PHONE.search("call 902-555-0100") and not PHONE.search("ra-0000016579406")
    assert not invented("5555" + "66667777") and invented("999999999999")
