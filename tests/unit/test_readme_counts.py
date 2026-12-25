"""The numbers in the README are counted today, by the same method, not remembered."""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def collected(folder: str) -> int:
    out = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", folder], cwd=ROOT, capture_output=True, text=True).stdout
    return int(re.search(r"(\d+) tests? collected", out).group(1))


def readme() -> str:
    return (ROOT / "README.md").read_text(encoding="utf-8")


def test_the_readme_test_counts_are_the_real_ones():
    text = readme()
    assert f"{collected('tests/unit')} unit tests" in text
    assert f"{collected('tests/contract')} contract tests" in text
    assert f"{collected('tests/e2e')} browser tests" in text


def test_the_readme_outside_check_line_is_the_one_in_the_result_file():
    import json
    got = json.loads((ROOT / "drill" / "outside-check.json").read_text(encoding="utf-8"))
    assert got["wrong"] == 0
    assert f"of {got['total']} predicted answers, {got['matched']} agree with the guide, {got['refused']} are not in it, and none disagrees" in readme()
