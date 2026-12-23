# Day Seven: test log

Each entry: the date, the command, the result in numbers.

## 22 Dec 2026: models, db, usage, shares

- Red: `.venv\Scripts\python -m pytest -q tests/unit` with the modules missing: `2 errors in 0.18s` (ImportError: cannot import name 'usage' from 'day_seven').
- Green: same command with the code written: `17 passed in 0.33s`.

## 22 Dec 2026: deals, diff, precheck, sheet, close, filing

- Red: `.venv\Scripts\python -m pytest -q tests/unit/test_deals.py tests/unit/test_diff.py`: `2 errors in 0.33s` (modules missing). Same for `test_precheck.py` (`1 error in 0.19s`) and for `test_sheet.py test_close.py test_filing.py` (`3 errors in 1.00s`).
- A wrong expectation of mine was caught by the independent hand calculation (exact fractions in a separate script): the shares are 42.80, 27.06, 14.63, 7.37, 3.20 (sum 95.06). The test was fixed, not the code.
- Green: `.venv\Scripts\python -m pytest -q tests/unit`: `84 passed in 31.53s`.

## 22 Dec 2026: calendar, receipts, agent steps, Cost Explorer file

- Red: `test_calendar_receipt.py test_agent_steps.py`: `2 errors in 0.51s`. Then 2 of the calendar tests failed on my own test (read_text turned CRLF into LF). Fixed the test.
- Green: `.venv\Scripts\python -m pytest -q tests/unit`: `102 passed in 14.93s`.

## 22 Dec 2026: drill, web, commands, gate

- Drill: red was `5 tests, 4 failed` (a locked database file on Windows, then a wrong action default). Green: `5 passed`.
- Web and commands: the tests were written together with the code, so they did not go red first. To show they can fail, each guard was broken on purpose:
  - host guard switched off: `FAILED test_host_guard_refuses_other_host`
  - origin guard switched off: `FAILED test_post_needs_same_origin`
  - button padding 2px, nav gap 2px, page 900px wide: the three tests in `tests/e2e/test_meter_can_fail.py` expect the fit measure to raise, and pass only because it does.
  All were put back and the tests pass again.
- Gate (`python tools\gate.py --no-live`): compile PASS, unit `122 passed`, contract `2 passed, 1 skipped`, browser `12 passed`.
- Live smoke (`python tools\live_smoke.py`): read only, `Launched or Committed opportunities: 0`, `Revenue attributions: 1`, agent messages `1 of at most 3`. The agent said the account is not ready for Revenue Measurement (no Marketplace listing). The text is shown as it came, under the label.
- Browser runs: headless, one at a time, 46 GB free at the start (floor 8 GB), no game running (process list read before the gate).

## 22 Dec 2026, part 2: agent panel, live reads, live drill, account rule, phone audit

- Account rule: `botocore` 1.45.5 gives `CustomerAwsAccountId` min 12, max 12, pattern `[0-9]{12}`. The client checks length and type, not the pattern. An 11 digit account is refused before sending. The stand in did not do that, so the drill had one miss; the same check now runs in `day_seven/validate.py` and the miss is gone (`20 of 20 matched`). A 12 character non digit account is still predicted `INVALID_VALUE`: that guess has no source.
- Phone audit (`tests/e2e/test_phone_audit.py`, 9 pages at 390 wide): red first, `9 failed` (touch targets of 21 to 42 px: the title link, the two nav links, text links, inputs, the receipt button). No cut text and no sideways scroll was found. After a 44 px minimum for links, buttons and inputs: `9 passed`.
- Agent panel and live drill tests were written together with the code, not red first. They cover: empty state, no agent connected, both answers with label and time, a failed ask, same origin, an unknown step; the live drill refusal sentence, a run on the stand in with one new attribution for each case, skipped cases with a reason, and kept misses.
- Gate after all of it (`tools\gate.py --no-live`): unit `134 passed`, contract `2 passed, 1 skipped`, browser `21 passed`.
- Live (Sandbox, read plus 2 agent messages, 35 seconds apart): attached the existing attribution (nothing made), `build 2026-12` read deals from the Sandbox (0 Launched or Committed), `ask 2026-12` sent the real ready message and the real cross-check with a document block. The agent read the document (it said the file has only a header row).

## 22 Dec 2026, part 3: readable agent text, buttons instead of commands, the empty close

- The markup, button and page tests were written together with the code, not red first. To show the markup tests can fail, escaping was switched off on purpose: `4 failed, 7 passed` (script tag, quote break out, ampersand, other raw html). It was put back: `11 passed`.
- Script tag test: agent text `<script>alert(1)</script>` is escaped in the unit test and, in a real browser, `window.__pwned` stays unset (`test_e2e_agent_text_is_readable_and_never_runs`).
- No page may tell a person to use the command line: `test_no_page_tells_a_person_to_use_the_command_line` reads the months page, the close card, the receipt, the drill page (with and without results) and a 404 page.
- Gate (`tools\gate.py --no-live`): unit `153 passed`, contract `2 passed, 1 skipped`, browser `29 passed` (phone audit now covers 11 pages, including the card with a long marked up answer).
- Agent messages this part: 0. The live pictures read the saved answers.

## 22 Dec 2026, part 4: kit v0.1.1 and account numbers in agent text

- Kit pin moved to `sandbox-window@v0.1.1` (commit `2bb979b`). First gate run: `1 failed, 152 passed`. The new stand in rule that each partner opportunity identifier is unique broke the demo helper, which gave two deals the same name. The helper now makes a unique identifier for each deal. Nothing else needed a change.
- Masking: `tests/unit/test_agent_mask.py` was red first: `8 failed` (7 showed that a 12 digit run in the agent's text reached the page, the label text, the error banner and the command output unmasked; 1 was my allow list). After the fix: `8 passed`. The raw text stays only in the local database (a test checks that).
- A test now scans every text file in git for 12 digit runs that are not invented. It found none that are real.
- Gate (`tools\gate.py --no-live`) after both: unit `161 passed`, contract `2 passed, 1 skipped`, browser `29 passed`. One earlier browser run showed a single failure on the 404 page while other tests ran beside it; the page test passes alone and in the clean gate.

## 22 Dec 2026, part 5: kit v0.1.2 and the shared mask

- Kit pin moved to `sandbox-window@v0.1.2` (commit `8cdf6a9`). Day Seven has one mask only: the kit's `redact.mask_text` and `redact.mask_account`. No copy of its own existed (the `ACCOUNT` pattern in `models.py` only checks a value, it masks nothing).
- New test `test_grouped_account_numbers_are_masked_and_look_alikes_are_left_alone`: 4-4-4 groups with dashes and with spaces are masked on the page, and an opportunity id, a date, money, a uuid and a 16 digit number are left alone. The raw text stays in the local database. This test was not shown red: the new behaviour comes from the kit, and it passed on the first run with v0.1.2.
- The git scan test now skips uuids (the last group of a uuid has 12 digits and is not an account).
- Gate (`tools\gate.py --no-live`): unit `162 passed`, contract `2 passed, 1 skipped`, browser `29 passed`.

## 22 Dec 2026, part 6: kit v0.1.3, the retire scope, the diagrams

- Kit pin moved to `sandbox-window@v0.1.3` (`3226cb5`). No test broke.
- `tests/unit/test_retire.py` was red first (`1 error`, module missing), then `10 passed`. It checks on the stand in: records the run makes are closed with the reason Other; a record from before, a record another tool makes at the same time, and a seed set record (`sbw:`) are never touched; the demo deals are untouched; an error inside the block still retires; one failure does not stop the others; a block that makes nothing writes nothing; the real client is put back; the live tools and the command use the scope.
- Diagrams rendered and looked at (see DECISIONS 32). The first render of the flow had two "no" branches from one question and a hexagon that wrapped "APPROVAL POINT 1" onto a lone "1". Both were fixed and the pictures retaken.
- Gate (`tools\gate.py --no-live`): unit `172 passed`, contract `2 passed, 1 skipped`, browser `29 passed`.

## 22 Dec 2026, part 7: one attribution for the live drill

- Red first: `tests/unit/test_drill.py` was rewritten for the new rules and run against the old code: `9 failed, 10 passed`. After the rewrite: `19 passed`.
- On the stand in the tests show: no new attribution; every entry the drill made ends INACTIVE (`active == []`); cap cases start clean (a 100.00 share on a key an earlier case used still gives OK; the 100.01 case still gives the cap error); the open months alternate and month bound cases keep their month; cases with a known entry run first; a reactivated entry is reported; the run refuses an attribution that holds an active entry (and that entry is untouched, and no prediction file is written); `needs_own_attribution` skips with its reason; a case that breaks is cleaned, reported and the run goes on; misses are kept; the assumption sentence is in the file.
- The drill page shows a live skip and an errored case apart from a miss (`test_drill_page_shows_live_skips_errors_and_misses_apart`, written with the code).
- Gate (`tools\gate.py --no-live`): unit `182 passed`, contract `2 passed, 1 skipped`, browser `29 passed`. Not run live.

## 22 Dec 2026: no cut words

- New browser test `tests/e2e/test_no_cut_words.py`: 13 pages and states at 1366, 1920 and 390 wide. It measured 1,304 cells and 2,281 tokens (words, numbers, dates, masked accounts). A token on two lines, or a clipped cell, fails. A second test shows the measure can fail.
- Red: 1 of 41 failed. The drill page at 390 wide broke every case id at its hyphens (19 of 20 rows).
- Fix: the Case cell text sits in one block (`drill.html`, `.case-cell` in `app.css`). Only the phone drill picture changed.
- Green: e2e 70 passed. Gate without live calls: unit 182, contract 2 passed and 1 skipped, browser 70.

## 22 Dec 2026: the new look

- New tests: `tests/unit/test_theme.py` (8), `tests/unit/test_look_parts.py` (26), `tests/e2e/test_look.py` (170), `tests/e2e/test_look_can_fail.py` (7). Each was run red before the code: round 1 had 100 of 139 browser tests failing and 6 of 7 theme tests failing; round 2 (About page, wax seal, fit, notched corners) had 34 of 41 failing. Nothing was written to make a test pass that it should fail.
- The look tests measure: tile words for each state, tiles in one row without clipping, the red marker against the clock, figures with commas right aligned under a double rule, seal words, the seal not covering text, the certificate beside the table and last on a phone, the three cards in a row, no request to another host, both fonts loaded, contrast of 4.5 to 1 on every page and state (lowest 4.96), no "fictional" or "demo" in showcase pages, the About link on every page, the wax parts, the fit at 1440 x 900 and 1264 x 710, and cut corners with no control under the frame.
- Green: gate without live calls: unit 216, contract 2 passed and 1 skipped, browser 251. `python -m pytest tests --ignore=tests/contract` in one process: 467 passed.

## 22 Dec 2026: a long name in the agent's words

- A picture of a real saved agent answer showed `partnercentral:GetPartnerReportingData` running out of its card on a 1366 and 1440 wide window.
- New browser test `test_a_long_name_in_the_agents_words_stays_inside_its_card` (3 sizes) in `tests/e2e/test_no_cut_words.py`. Red: 2 of 3 failed (laptop, desktop). Fix: `.agent-text { overflow-wrap: anywhere; }`. Green: 3 of 3.
- Gate without live calls: unit 216, contract 2 passed and 1 skipped, browser 254.

## 22 Dec 2026: the film plan and harness

- New file `tests/unit/test_film_plan.py` (23 tests): captions under 3 minutes and fast enough to speak, no label word and no dash between words, who and the problem in the first 10 seconds, the true story by second 25, every caption in exactly one shot, the time of each shot against its captions, one zoom at most and never past 2 times, no other company name in the film words, the live numbers only from a live run, the story file against the captions, the zoom maths, the caption size.
- Written red first: the module did not exist (collection error), then 5 failed on the first green run (a wrong caption speed, shot times, the live number rule, the shot list file, the story file), then 3 more rounds red then green for the no other name rule, the caption size (3.75 times too big in the dry run) and the zoom limit (the dry run could not move sideways).
- Green: unit 239 (216 before). Browser and contract suites were not run again: no code under `src` changed.
- Dry run of the harness on the stand in: 14 shots, 157.63 s, 1920 x 1080, 0 page errors on our own pages. It is not the film.

## 23 Dec 2026: the try-it walk, the cover and the gate

- New tests: `tests/unit/test_try_it.py` (9), `tests/e2e/test_try_it.py` (59: the walk opens offline with no request leaving the folder, can be done with the app's own buttons, no control is dead, no word is cut at 3 widths, no page runs sideways, each page loads in under 2 seconds with both fonts), `tests/unit/test_cover.py` (2), `tests/unit/test_about_film_note.py` (4), `tests/unit/test_outside_check.py` (8), and the film plan tests in `tests/unit/test_film_plan.py` (34).
- Gate without live calls: compile PASS, unit 273, contract 2 passed and 1 skipped, browser 313 (162 s). All PASS.

## 23 Dec 2026, later: the label word and agent label tests

- `tests/unit/test_try_it.py` has a label word test over every try-it page (10 tests). `tests/unit/test_no_agent_label_in_showcase.py` (8) checks that no gallery page and no try-it page carries the agent label. Unit total: 282. Browser: 313 (unchanged).
