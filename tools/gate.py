"""The gate. Order: compile, unit, contract on the stand in, end to end, then the live smoke if a key exists.

Run one suite with `--only unit`. Browser tests read free memory first (floor 8 GB, they skip under it) and run one at a
time with no window.

One thing is opt in, through the environment:
- PCKIT_KEY_FILE names a Sandbox key file (JSON). Only then does the gate add the live smoke step. Without it the gate runs
  four steps and calls no AWS.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable


def key_file(env=None) -> Path | None:
    """The key file named in PCKIT_KEY_FILE, when that file exists. There is no other place to look."""
    named = (os.environ if env is None else env).get("PCKIT_KEY_FILE")
    return Path(named) if named and Path(named).is_file() else None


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
    steps = {
        "compile": [PY, "-m", "compileall", "-q", "src", "tools", "tests"],
        "unit": [PY, "-m", "pytest", "-q", "tests/unit"],
        "contract": [PY, "-m", "pytest", "-q", "tests/contract"],
        "e2e": [PY, "-m", "pytest", "-q", "tests/e2e"],
        "live": [PY, "tools/live_smoke.py"],
    }
    wanted = [args.only] if args.only else [s for s in steps if not (s == "live" and (args.no_live or key_file() is None))]
    results = {name: step(name, steps[name]) for name in wanted}
    print("\n" + "\n".join(f"{n:9} {'PASS' if ok else 'FAIL'}" for n, ok in results.items()))
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
