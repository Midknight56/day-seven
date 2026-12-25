# The film

The film: https://www.youtube.com/watch?v=YWt0pGo0Sos

The film is 2:42 long, with a 15 second cut for phones. Most of it shows Day Seven running on its in memory copy of the Partner Central service, with invented customers, because the Sandbox holds no Launched deal and refuses a revenue entry for any other stage. Four parts are real.

## What each part is

| Part | What it is | Real data |
| --- | --- | --- |
| Opening card, day counter, build, shares, the share over 100 percent, the fix, the approval card, filed, receipt, sealed | The app (`dayseven serve --demo ... --showcase`) on its in memory copy of the service | No. Invented customers and invented accounts |
| AWS blog post, shown twice | AWS's own page, as it is on AWS's site | Yes, AWS's own words, the quoted sentence marked |
| AWS Partner Central guide page | AWS's own page, as it is on AWS's site | Yes, AWS's own words |
| The draft deal card (the AWS agent asks to write a draft deal, a named person approves) | The app's own card, played back from a real run: the request and the answer of the AWS agent from our run on the Sandbox on 25 Dec 2026, word for word. The approval time on the card is the film's clock | Yes. [docs/recorded/draft-deal-2026-12-25.json](recorded/draft-deal-2026-12-25.json) |
| The outside check in a terminal | `python tools/outside_check.py`, run against AWS's guide on 25 Dec 2026 | Yes. 20 planted cases: 11 agree with the guide, 9 are not in it, 0 disagree. The file is [drill/outside-check.json](../drill/outside-check.json) |

## Why most of it is not on the Sandbox

The Sandbox lists no solution, and AWS's own example solution is refused with "added to the opportunity is not Valid". A deal cannot reach Committed or Launched without one. A revenue entry for a deal that is not Launched fails with "The opportunity must be in the Launched stage." Anyone can reproduce both answers in the Sandbox catalog.

## What the Sandbox did run

Three kinds of real message went to the Partner Central agent: the ready check, the cross check with a document block, and the draft deal. The raw answers are in [docs/recorded](recorded). Our company name is covered in them, and nothing else of the agent's words is changed.

## The filing scene

The filing on the in memory copy answers at once. The page shows its working note, "Filing. AWS takes up to 250 shares in one batch.", only for an instant. So the film keeps the page's own submit back for 1.5 seconds so that the note can be read, then sends it. The button, the note and the filing are the page's own. Only the wait is the film's.

## The captions

[docs/film/day-seven.srt](film/day-seven.srt) holds the words of the voice, cue by cue. The recorder, the cut and the sound were made with a separate film tool kit and are not part of this product.
