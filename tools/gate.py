"""The gate. Order: compile, unit, contract on the stand in, end to end, then the live smoke if a key exists.

It looks at the process list first and refuses the whole gate if a game runs. Run one suite with `--only unit`.
Browser tests read free memory first (floor 8 GB) and run one at a time with no window.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
GAME = re.compile(r"-Shipping|Marvel|Fortnite|Cyberpunk|eldenring|Cities2|HELLDIVERS", re.I)
NOT_A_GAME = re.compile(r"EOSOverlayRenderer|CrashReport", re.I)
KEY_FILE = Path.home() / ".cloudflare" / "aws-pc-sandbox-key.local.json"


def games_running() -> list[str]:
    out = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-Process).ProcessName | Sort-Object -Unique"],
                         capture_output=True, text=True).stdout.split()
    return sorted(n for n in out if GAME.search(n) and not NOT_A_GAME.search(n))


def step(name: str, cmd: list[str]) -> bool:
    started = time.time()
    print(f"\n== {name}", flush=True)
    code = subprocess.run(cmd, cwd=ROOT).returncode
    print(f"== {name}: {'PASS' if code == 0 else 'FAIL'} in {time.time() - started:.1f}s", flush=True)
    return code == 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=("compile", "unit", "contract", "e2e", "live"))
    ap.add_argument("--no-live", action="store_true")
    args = ap.parse_args()
    if args.only is None:
        running = games_running()
        if running:
            print(f"A game is running ({', '.join(running)}). The whole gate is refused. Run one suite with --only.")
            return 3
    steps = {
        "compile": [PY, "-m", "compileall", "-q", "src", "tools", "tests"],
        "unit": [PY, "-m", "pytest", "-q", "tests/unit"],
        "contract": [PY, "-m", "pytest", "-q", "tests/contract"],
        "e2e": [PY, "-m", "pytest", "-q", "tests/e2e"],
        "live": [PY, "tools/live_smoke.py"],
    }
    wanted = [args.only] if args.only else [s for s in steps if not (s == "live" and (args.no_live or not KEY_FILE.exists()))]
    results = {name: step(name, steps[name]) for name in wanted}
    print("\n" + "\n".join(f"{n:9} {'PASS' if ok else 'FAIL'}" for n, ok in results.items()))
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
