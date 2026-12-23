On 19 November 2026 the AWS Partner Network blog told the story of EngFlow, a software partner. Jan Keromnes, its Sales Engineer and Cloud Alliances Lead, said the company implemented AWS Revenue Measurement because "we knew we were driving significantly more AWS consumption than we were recognized for". Once it measured, he said, "we're seeing more than 10x the attributed revenue compared to what we could previously demonstrate". The same post says that "Starting January 1, 2027, Revenue Measurement attributed revenue will be used to determine AWS Partner funding benefits". Source: [AWS Partner Network blog, 19 November 2026](https://aws.amazon.com/blogs/apn/unlock-revenue-insights-in-the-new-attributed-revenue-dashboard/).

AWS also sets a clock on the monthly split. A partner may change last month's entry "until the end of the 7th day of the current month (UTC)", and a change to a finalized month "is rejected with the error code IMMUTABLE_ALLOCATION" ([AWS Partner Central guide](https://docs.aws.amazon.com/partner-central/latest/developer-guide/working-with-revenue-attribution.html)).

# Day Seven

Day Seven closes the monthly AWS revenue split before AWS locks it. It is for the partner operations person who builds the split by customer each month, and for the manager who signs it off.

It reads your usage by customer, matches each customer to a Launched deal, works out each share to the cent with exact arithmetic, checks the rows before any AWS call, and shows an approval card. After a named person types the month and says yes, it files the shares in batches of 250 and keeps a receipt. Nothing is written to AWS before that yes.

The theme fit is Track 3, Partnership Orchestration: it ties a usage file, the Partner Central deals and a person's approval to the Revenue Measurement entries that decide funding. It uses the Partner Central APIs (the Revenue Measurement attribution calls and the opportunity calls) and the Partner Central agent through the Partner Central MCP server, which checks each close in read only messages.

One step has not run on the live Sandbox. A revenue entry needs a Launched opportunity, and the Sandbox has none that we can make. Filing, the cap, the lock and the drill ran on a stand in built from the AWS service definition. `drill/results.json` says so.

## Judging criteria at a glance

**Technological Implementation.** "How thoroughly and skillfully does the project use AWS Partner Central agents through the AWS Partner Central MCP Server, the AWS Partner Central APIs, or both? Does the project reflect genuine effort and a working, non-trivial implementation?"
The code is 2,679 lines in 24 files with 282 unit tests, 2 contract tests and 313 browser tests, all passing today with no AWS call. It sends the Revenue Measurement task call with a revision check, retries only CONCURRENT_MODIFICATION and INTERNAL_ERROR (3 times, waits of 2, 4 and 8 seconds), and puts rows that set an entry to INACTIVE first so the 100 percent cap does not trip. Each task body is checked against the service definition before it is sent. The agent is reached through the MCP server: 2 real messages ran on the Sandbox, one ready check and one cross check with a document block. Check it: [src/day_seven/shares.py](https://github.com/Midknight56/day-seven/blob/main/src/day_seven/shares.py), [src/day_seven/precheck.py](https://github.com/Midknight56/day-seven/blob/main/src/day_seven/precheck.py), [src/day_seven/filing.py](https://github.com/Midknight56/day-seven/blob/main/src/day_seven/filing.py), [src/day_seven/validate.py](https://github.com/Midknight56/day-seven/blob/main/src/day_seven/validate.py), [src/day_seven/agent_steps.py](https://github.com/Midknight56/day-seven/blob/main/src/day_seven/agent_steps.py).

**Design.** "Does the project deliver a complete, coherent product experience, not just a technical proof of concept?"
There are months, close, receipt, drill and about pages, seven large day tiles with a time rule to the lock, and a certificate with a red wax seal that reads FILED and then SEALED. The seal never says SEALED before the lock. Every page has an empty, loading and error state. The Approve button stays off while a finding blocks it. Every control is at least 44 pixels high and a phone audit measures it. Accounts show only the first 4 and last 4 digits. Check it: [src/day_seven/web/app.py](https://github.com/Midknight56/day-seven/blob/main/src/day_seven/web/app.py), [src/day_seven/web/templates/close.html](https://github.com/Midknight56/day-seven/blob/main/src/day_seven/web/templates/close.html), [tests/e2e/test_phone_audit.py](https://github.com/Midknight56/day-seven/blob/main/tests/e2e/test_phone_audit.py).

**Potential Impact.** "Does the project make a credible, specific case for solving a real problem for a real audience, and does the solution actually address that problem based on what's demonstrated?"
The real problem is the lock at the end of day 7 (UTC) and the funding decision from 1 January 2027. Day Seven counts the hours to the lock, builds on days 1 to 7, and writes 3 calendar reminders each month. We have no measured time saving yet. The demo month has 5 invented customers and 30002.00 in usage. It gives the 5 customers shares of 42.80, 27.06, 14.63, 7.37 and 3.20 percent, which add up to 95.06, and leaves the 4.94 percent of shared overhead unattributed. Check it: [src/day_seven/close.py](https://github.com/Midknight56/day-seven/blob/main/src/day_seven/close.py), [src/day_seven/calendar_file.py](https://github.com/Midknight56/day-seven/blob/main/src/day_seven/calendar_file.py), [demo/README.md](https://github.com/Midknight56/day-seven/blob/main/demo/README.md).

**Innovation/Idea.** "How creative and novel is the concept and does the project differ from existing concepts?"
The idea is to treat the month end as a deadline with a clock, a drill and a receipt. The drill runs 20 planted cases (a cap at 100.01 percent, a locked month, 251 rows, a stale revision and others) and writes its predictions to a file before any case runs. The agent's answers carry the label "Written by the AWS agent. Check it." and are never trusted to approve anything. Check it: [src/day_seven/drill.py](https://github.com/Midknight56/day-seven/blob/main/src/day_seven/drill.py), [drill/cases.yaml](https://github.com/Midknight56/day-seven/blob/main/drill/cases.yaml), [drill/predictions.json](https://github.com/Midknight56/day-seven/blob/main/drill/predictions.json).

**Presentation.** "Does the video clearly demonstrate the project working end-to-end? Does the pitch communicate what problem is solved, who it's for, and why it matters? Is the overall presentation easy to follow?"
The demo video is 2 minutes 38 seconds long. It has a voice and captions, and it shows the day counter, the close sheet, a share over 100 percent caught before filing, the AWS agent's answer under its label, the approval card, the filed and sealed seals, and the outside check against AWS's guide.

Film: https://www.youtube.com/watch?v=NwVoVfUh-ZQ

The two diagrams are in this repository: [docs/diagrams/architecture.mmd](https://github.com/Midknight56/day-seven/blob/main/docs/diagrams/architecture.mmd) and [docs/diagrams/flow.mmd](https://github.com/Midknight56/day-seven/blob/main/docs/diagrams/flow.mmd), drawn as pictures below.

![Architecture](docs/pictures/architecture.png)

![Flow with the approval points](docs/pictures/flow.png)

## Try it

Try it online, with no login and no AWS account: https://day-seven-walk.pages.dev/. It is a recorded walk through one month, built from the app's own pages by `python tools/build_try_it.py`.

To run the app yourself you need Python 3.12 or newer. No AWS account is needed for the demo.

```
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\dayseven serve --demo day5 --port 8766
```

Open `http://127.0.0.1:8766/`. The demo shows invented data on an in memory stand in and touches no account. Other demo states: `built`, `empty`, `cap`, `filed`, `sealed` and `missed`.

To run the tests:

```
.venv\Scripts\python tools\gate.py --no-live
```

The gate has 4 steps: compile, unit, contract and browser. No test calls AWS. The gate refuses to run while a game is running on the PC.

## What it does

1. Reads your usage by customer (your own csv, or the Cost Explorer "Download as CSV" by linked account).
2. Matches each customer to its Launched opportunity and works out each share, to the cent, with exact arithmetic.
3. Compares with what AWS already holds for the month.
4. Checks the rows before any AWS call: the 100 percent cap, the lock, unknown deals, bad numbers.
5. Shows an approval card. The Approve button stays off while a finding blocks it.
6. After a person types the month and their name, files the shares in batches of 250 and keeps a receipt.

## What runs on real data in the film

Five parts of the film are real. They are AWS's own blog post and AWS's Partner Central guide page, shown as they are on AWS's site, one real answer of the AWS agent, asked from our own AWS account (it was recorded earlier the same day, and the company name in it is covered), and the outside check, run on the day against AWS's guide.

The rest of the film shows the app working in an in memory copy of the Partner Central service, with the showcase customers. The reason is what the Sandbox answers today. The solution S-1234567 from AWS's documents is refused with "added to the opportunity is not Valid", and the Sandbox lists no solution. Committed and Launched need a valid solution. A revenue entry for a deal that is not Launched fails with "The opportunity must be in the Launched stage." Anyone can reproduce both answers in the Sandbox catalog.

## Set up and use

```
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
```

```
dayseven init --name "My product" --tenancy MULTI_TENANT
dayseven build 2026-12 --usage usage.csv
dayseven check 2026-12
dayseven send 2026-12
dayseven serve --port 8766
dayseven approve 2026-12 --by "Your Name" --confirm 2026-12
dayseven file 2026-12
dayseven receipt 2026-12
```

The same steps work from the pages (`dayseven serve`): build from an uploaded usage file, check, send for approval, approve, and ask the AWS agent. No command line is needed on a page.

`dayseven status` lists every month. `dayseven tick` is safe to run any number of times. `dayseven calendar --out day-seven.ics` writes the reminders. `dayseven init --attribution <id>` attaches an attribution that already exists and makes nothing.

## Usage files

`TenantCsv` header: `month,customer_aws_account_id,customer_name,amount_usd`. A row with the account `OVERHEAD` is shared use that belongs to no customer.

`CostExplorerCsv` reads the Cost Explorer page export (build it with `--source costexplorer`). A zero or negative amount files no row.

## Safety

The close sheet holds full account numbers and stays on this PC. Everything shown on a page masks accounts to the first 4 and last 4 digits. The code only works in the AWS Partner Central Sandbox catalog. Licence: Apache 2.0.
