"""The outside check: do the answers Day Seven predicts agree with AWS's own guide pages?

It downloads one public AWS guide page today (read only, no login, no AWS account, no write) and, for each of the 20
planted cases in drill/cases.yaml, looks for the exact sentence in which AWS wrote the rule that settles that case.
Each case ends in one of four ways, and none is ever dropped:
  matched     the sentence is on the page, and the answer that sentence gives is the answer Day Seven predicted
  wrong       the sentence is not on the page (the page changed), or it gives a different answer than Day Seven predicted
  no_answer   the guide has no sentence that settles this case (it is checked that the page holds none of the words that would)
  unreadable  the page could not be read (blocked or no network). A film is never made from a file that holds one.
In the summary, `refused` counts no_answer and unreadable together: the guide gave no answer.

The sentences are AWS's. The table below only says which sentence settles which case and what answer it gives: that reading
is ours, and it is written in the open so a reader can disagree with it.
Usage: python tools/outside_check.py        writes drill/outside-check.json
"""
from __future__ import annotations

import datetime
import html
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "drill" / "results.json"
OUT = ROOT / "drill" / "outside-check.json"
AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
BASE = "https://docs.aws.amazon.com/partner-central/latest/developer-guide/"
PAGES = {"attribution": BASE + "working-with-revenue-attribution.html"}

CAP = "The total RevenueSharePercent across all active entries of a Revenue Attribution ID for the same month must not exceed 100%."
CAP_CODE = "An entry that would exceed it is rejected during asynchronous validation with the error code ALLOCATION_CAP_EXCEEDED"
WINDOW = "Partners can update last month's entry until the end of the 7th day of the current month (UTC)."
FINAL = "A change to a finalized month is rejected with the error code IMMUTABLE_ALLOCATION"
BATCH = "accepts up to 250 allocation changes per task"
UPDATE_ID = "RevenueAttributionAllocationId \u2014 required for UPDATE"
STATUS = "Status (optional) \u2014 ACTIVE or INACTIVE"

# case id -> (the sentence that settles it, the answer that sentence gives)
SETTLED = {
    "cap-just-under": (CAP, "OK"),
    "cap-exactly-100": (CAP, "OK"),
    "cap-just-over": (CAP_CODE, "ALLOCATION_CAP_EXCEEDED"),
    "percent-above-100": (CAP_CODE, "ALLOCATION_CAP_EXCEEDED"),
    "rows-251": (BATCH, "OK"),                       # 251 rows need 2 tasks of at most 250, and each task is fine
    "update-without-allocation-id": (UPDATE_ID, "NOT_SENT"),   # an UPDATE needs the id, so Day Seven does not send it
    "set-inactive": (STATUS, "OK"),
    "normal-three-customers": (WINDOW, "OK"),
    "normal-five-customers": (WINDOW, "OK"),
    "normal-one-customer": (WINDOW, "OK"),
    "locked-month": (FINAL, "IMMUTABLE_ALLOCATION"),
}
# Cases the guide does not settle. Each lists words that would settle it: the page must hold none of them.
SILENT = {
    "unknown-opportunity": ["does not exist", "no such opportunity"],
    "account-11-digits": ["12 digits", "12-digit", "twelve digit"],
    "percent-3-decimals": ["two decimal", "2 decimal", "decimal places"],
    "duplicate-key": ["duplicate", "more than once", "same entity"],
    "stale-revision": ["task is rejected with ConflictException", "allocation task with an old revision", "stale revision"],
    "month-too-old": ["older than last month", "two months", "months before"],
    "refile-no-change": ["unchanged entries", "identical entries", "nothing to send", "already filed"],
    "overhead-only": ["overhead"],
    "two-deals-one-account": ["same account", "same customer account", "two opportunities"],
}


# Said by hand, in the open: why a near miss is still counted as no answer.
NOTES = {"stale-revision": "The page says a mismatched Revision is rejected with ConflictException and REVISION_MISMATCH, in the text about updating an "
                           "attribution. It does not say it for the allocation task, so it is counted as no answer."}


def page_text(raw: str) -> str:
    raw = re.sub(r"<script.*?</script>|<style.*?</style>", " ", raw, flags=re.S | re.I)
    raw = re.sub(r"</?(b|i|u|em|strong|span|a|small|sup|sub|font|abbr|code)(\s[^>]*)?>", "", raw, flags=re.I)   # inline tags do not split a sentence
    text = html.unescape(re.sub(r"<[^>]+>", " ", raw)).replace("\u00a0", " ").replace("\u2019", "'")
    return re.sub(r"\s+", " ", text)


def squash(s: str) -> str:
    """Spaces before punctuation do not count: AWS's pages put a space around code words."""
    return re.sub(r"\s+([.,;:)])", r"\1", re.sub(r"\s+", " ", s)).strip()


def fetch(url: str) -> tuple[int, str]:
    request = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "text/html"})
    try:
        with urllib.request.urlopen(request, timeout=30) as reply:
            return reply.status, reply.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, ""
    except (OSError, ValueError):
        return 0, ""


def predicted(path: Path = RESULTS) -> dict[str, str]:
    """What Day Seven predicts for each case: the verdict written before any answer existed."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return {r["case"]: r["predicted_verdict"] for r in data["results"]}


def run(read=fetch, today: str | None = None, preds: dict[str, str] | None = None) -> dict:
    today = today or datetime.date.today().isoformat()
    preds = preds if preds is not None else predicted()
    pages: dict[str, tuple[int, str]] = {}
    for key, url in PAGES.items():
        code, raw = read(url)
        pages[key] = (code, squash(page_text(raw)))
    code, text = pages["attribution"]
    link = PAGES["attribution"]
    checks = []
    for case, ours in preds.items():
        if code != 200 or not text:
            status, why = "unreadable", f"the guide page answered HTTP {code}"
            sentence = ""
        elif case in SETTLED:
            sentence, guide_says = SETTLED[case]
            if squash(sentence) not in text:
                status, why = "wrong", "the sentence is not on the page any more"
            elif guide_says != ours:
                status, why = "wrong", f"the guide gives {guide_says}, Day Seven predicted {ours}"
            else:
                status, why = "matched", f"the guide gives {guide_says}"
        elif case in SILENT:
            sentence = ""
            found = [w for w in SILENT[case] if w.lower() in text.lower()]
            status, why = ("wrong", f"the page holds {found}: read it by hand") if found else ("no_answer", NOTES.get(case, "no sentence on the page settles it"))
        else:
            sentence, status, why = "", "wrong", "the case is not in the table of this tool"
        checks.append({"case": case, "predicted": ours, "status": status, "why": why, "sentence": sentence, "link": link, "http": code})
    count = lambda s: sum(1 for c in checks if c["status"] == s)
    return {"kind": "outside-check", "date": today,
            "what": "The verdicts Day Seven predicts for its 20 planted cases, against the exact sentences in AWS's Partner Central guide, downloaded that day.",
            "answers_written_by": "AWS (the Partner Central developer guide)",
            "total": len(checks), "matched": count("matched"), "refused": count("no_answer") + count("unreadable"),
            "wrong": count("wrong"), "unreadable": count("unreadable"), "checks": checks}


def main() -> int:
    result = run()
    OUT.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for c in result["checks"]:
        print(f"{c['status']:10} {c['case']:30} {c['predicted']:24} {c['why']}")
    print(f"{result['matched']} matched, {result['refused']} no answer in the guide, {result['wrong']} wrong (the guide says something else), of {result['total']}. "
          f"Written to drill/outside-check.json")
    return 1 if result["unreadable"] else 0


if __name__ == "__main__":
    sys.exit(main())
