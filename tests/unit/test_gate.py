"""The gate runs the same on any machine. The game guard and the key file are opt in, through the environment."""
import sys
from pathlib import Path

from tools import gate




def test_the_key_file_comes_only_from_the_environment(tmp_path):
    assert gate.key_file({}) is None
    named = tmp_path / "key.json"
    assert gate.key_file({"PCKIT_KEY_FILE": str(named)}) is None          # a name for a file that is not there
    named.write_text("{}", encoding="utf-8")
    assert gate.key_file({"PCKIT_KEY_FILE": str(named)}) == named


def test_the_gate_source_names_no_fixed_path_in_a_home_folder():
    source = Path(gate.__file__).read_text(encoding="utf-8")
    assert ".cloudflare" not in source and "Path.home()" not in source


def test_a_plain_run_makes_four_steps_and_no_live_call(monkeypatch):
    ran = []
    monkeypatch.setattr(gate, "step", lambda name, cmd: ran.append(name) or True)
    monkeypatch.setattr(sys, "argv", ["gate.py", "--no-live"])
    assert gate.main() == 0
    assert ran == ["compile", "unit", "contract", "e2e"]


