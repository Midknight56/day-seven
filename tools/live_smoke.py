"""A small read only look at the real Sandbox. At most 3 agent messages. Prints the count.

It makes nothing and files nothing. Account numbers are never printed.
"""
from __future__ import annotations

import sys
import tempfile

from pckit import revenue

from day_seven import agent_steps, deals, retire
from day_seven.context import make_live

MAX_MESSAGES = 3


def main() -> int:
    ctx = make_live(tempfile.mkdtemp(prefix="dayseven-smoke-"))
    if ctx.settings.key_file is None:
        print("No key file. Live smoke skipped. Set PCKIT_KEY_FILE to the path of your Sandbox key file (JSON) to run it.")
        return 0
    with retire.retiring(ctx) as scope:   # anything this run makes in the Sandbox is closed at the end
        found = deals.refresh(ctx)
        print(f"Launched or Committed opportunities: {len(found)}")
        attributions = list(revenue.list_attributions(ctx.settings, client=ctx.revenue))
        print(f"Revenue attributions: {len(attributions)}")
        note = agent_steps.ready(ctx, "2026-12")
        print("Agent said (labelled):")
        print(agent_steps.render_note(note)[:400])
    print(f"Records made and retired by this run: {len(scope.retired)}")
    print(f"Agent messages sent: {ctx.pacer.sent} of at most {MAX_MESSAGES}")
    return 0 if ctx.pacer.sent <= MAX_MESSAGES else 1


if __name__ == "__main__":
    sys.exit(main())
