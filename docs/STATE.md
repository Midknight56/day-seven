# Day Seven: state

Updated 22 Dec 2026 (the new look).

## Built and tested

All of: data store, usage readers (own csv, Cost Explorer file), share method, deals, precheck, diff, close sheet, close steps and tick, filing, receipts, calendar file, agent steps, drill, web pages (months, close card, receipt, drill, about), the `dayseven` commands, the gate.

Tests: 282 unit, 2 contract (1 live, skipped), 313 browser. A plain `python -m pytest tests` in one process passes (467 without the contract folder). See `docs/TEST-LOG.md`.

## Not run live

The Sandbox has no Launched opportunity yet (AWS: "The opportunity must be in the Launched stage."), so a revenue entry cannot be made there. Every filing path, the cap, the lock and the drill ran on the kit's in memory stand in. `drill/results.json` and the drill page say "Not run live". When a Launched opportunity exists, nothing in the code changes: the same steps run against the Sandbox.

## Run live (Sandbox, read only)

Deals are read from the real Sandbox by `dayseven build`. `dayseven ask` sends the real ready and cross-check messages (the cross-check carries a document block). The close card shows both answers.

## Open

- `dayseven drill --live` is written and tested on the stand in, never run live. It refuses to start until a Launched opportunity exists. It uses one attribution (the one attached), runs each case in an open month and sets its entries INACTIVE afterwards (DECISIONS 33). It assumes INACTIVE entries do not count toward the 100 percent cap: unverified.
- Filing stays on the stand in until a Launched opportunity exists.
- The bill download of the Billing console is not read. The Cost Explorer export is.
