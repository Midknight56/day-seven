# Day Seven film: notes

The film is made with the shared film system (record, edit, score, voice, proofs), not with code in this repo. This folder holds what belongs to the entry: the words, the shot list and the story. The film files stay out of git.

## What is here

| File | What it is |
| --- | --- |
| `day-seven.srt` | The captions, which are also the voice script. 32 lines. Two numbers are written as `{TOTAL}` and `{OUTSIDE}` and are filled from `drill/outside-check.json` and from nothing else. |
| `shots.json` | The shot list as data: for each shot its captions, whether it is real or runs on the in memory copy, the screen, the action, the data, what it waits on and its one zoom. |
| `SHOTLIST.md` | The same list as a page to read. `python tools/film/plan.py shotlist` writes it. |
| `../story.json` | The story, the place, the whole job, the real data and the outside check, in the form `film_check.py` reads. |
| `../../tools/film/plan.py` | The rules for the words and the shot list, and the number filling. No browser and no video code. |
| `../../tools/outside_check.py` | The outside check: 20 predicted answers against the exact sentences on AWS's guide page, read that day. Writes `drill/outside-check.json`. |

## Commands

```bash
python tools/film/plan.py check
python tools/film/plan.py shotlist
python tools/film/plan.py captions --out final.srt
python tools/outside_check.py
```

## How the film is made

- The app is taken from a pinned git archive of this repo and served on loopback, with the showcase switch on. The recorder drives it with real inputs at 60 frames a second. Real parts: AWS's own blog post and guide page, one real answer of the AWS agent (saved earlier the same day), and a real run of the outside check. The rest runs on the in memory copy of the service, because the Sandbox cannot move a deal past Business Validation today.
- Every caption is true over its shot: over a shot that runs on the in memory copy, no caption says that AWS answered, took, accepted, refused, locked or matched something (a test checks this).
- Another company's name is never in the film. On AWS's own blog page the names are covered by an ink bar and the text itself leaves the page.
- Voice: the free voice of the film system. Music and sounds: made by code, no samples, no fee, no credit line.

## What waits

The shots marked BLOCKER in the shot list are filmed again on real data if AWS opens Business Validation in the Sandbox. The real shots are not filmed again.

## Names the film covers

The film covers some names with an ink bar. The names are not kept in this repo. Set the variable `DAYSEVEN_COVER_NAMES` (names separated by commas), or write one name per line in the file `.cover-names` in the repo folder (git ignores that file). The shot list says `"mask": "cover_names"` and `tools/film/plan.py` (`cover_names`, `resolve_mask`) reads the names. With neither set, nothing is covered.
