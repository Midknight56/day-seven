"""No word, number, date or masked account number is broken across two lines in a table cell or a list row.

A word that wraps at a space is fine. A token (a run of characters with no space) whose letters sit on two lines is a cut.
The test counts what it measured, so a test that measures nothing fails.
"""
import pytest

from tests.e2e.conftest import Watch

SIZES = {"laptop": (1366, 768), "desktop": (1920, 1080), "phone": (390, 844)}
PAGES = [("built", "/close/2026-12"), ("empty", "/close/2026-12"), ("day5", "/"), ("day5", "/close/2026-12"), ("cap", "/close/2026-12"),
         ("filed", "/close/2026-12"), ("filed", "/receipt/2026-12"), ("missed", "/close/2026-12"), ("sealed", "/"), ("sealed", "/close/2026-12"),
         ("day5", "/drill"), ("day5", "/close/2026-01"), ("filed", "/"), ("day5", "/about")]

CUT = """() => {
  const rows = [...document.querySelectorAll('td, th, li, dd, dt, tr > *')].filter(e => e.offsetParent !== null);
  let cells = 0, tokens = 0; const bad = [];
  for (const cell of rows) {
    cells++;
    const walker = document.createTreeWalker(cell, NodeFilter.SHOW_TEXT);
    let node;
    while ((node = walker.nextNode())) {
      const parent = node.parentElement;
      if (!parent || parent.offsetParent === null) continue;
      const text = node.textContent;
      const re = /\\S+/g; let m;
      while ((m = re.exec(text))) {
        tokens++;
        const range = document.createRange();
        range.setStart(node, m.index); range.setEnd(node, m.index + m[0].length);
        const rects = [...range.getClientRects()].filter(r => r.width > 0);
        if (rects.length < 2) continue;
        const h = Math.min(...rects.map(r => r.height));
        const lines = new Set(rects.map(r => Math.round((r.top + r.height / 2) / (h * 0.6))));
        if (lines.size > 1) bad.push('cut token "' + m[0].slice(0, 40) + '" in ' + cell.tagName + ' ' + (cell.textContent.trim().slice(0, 30)));
      }
    }
    const cs = getComputedStyle(cell);
    if (cs.overflowX !== 'visible' && cell.scrollWidth > cell.clientWidth + 1) bad.push('clipped cell ' + cell.textContent.trim().slice(0, 30));
  }
  return {cells, tokens, bad};
}"""

TOTAL = {"cells": 0, "tokens": 0}


@pytest.mark.parametrize("size", list(SIZES))
@pytest.mark.parametrize("scenario,path", PAGES, ids=[f"{s}{p}" for s, p in PAGES])
def test_no_word_or_number_is_cut(browser, serve, scenario, path, size):
    s = serve(scenario)
    if path == "/close/2026-12":
        s.ctx.db.add_note("2026-12", "ready", "2027-01-05T09:00:00+00:00", "s1", "- **Listings:** 0 found\n- O16579401 is Launched.")
    w, h = SIZES[size]
    page = browser.new_page(viewport={"width": w, "height": h})
    watch = Watch(page)
    page.goto(f"{s.base}{path}")
    result = page.evaluate(CUT)
    TOTAL["cells"] += result["cells"]; TOTAL["tokens"] += result["tokens"]
    assert result["bad"] == [], f"{path} at {w}: {result['bad']}"
    assert [e for e in watch.errors if "404" not in e] == []
    page.close()


def test_the_measure_can_fail(browser):
    """A narrow cell with a long word must be reported, or the test above proves nothing."""
    page = browser.new_page(viewport={"width": 1366, "height": 768})
    page.set_content('<table><tr><td style="width:40px;overflow-wrap:anywhere">Committed 42.80 1234…9012</td></tr></table>')
    result = page.evaluate(CUT)
    page.close()
    assert result["bad"], "the measure did not see a cut word"


def test_it_measured_something():
    print(f"\nmeasured {TOTAL['cells']} cells and {TOTAL['tokens']} tokens")
    assert TOTAL["cells"] > 100 and TOTAL["tokens"] > 300


INSIDE = """() => {
  const bad = [];
  for (const box of document.querySelectorAll('.agent-text')) {
    const card = box.closest('.card').getBoundingClientRect();
    const walker = document.createTreeWalker(box, NodeFilter.SHOW_TEXT); let n;
    while ((n = walker.nextNode())) {
      if (!n.textContent.trim()) continue;
      const range = document.createRange(); range.selectNodeContents(n);
      for (const r of range.getClientRects()) if (r.width > 0 && (r.right > card.right - 8 || r.left < card.left)) bad.push('runs out of its card: "' + n.textContent.trim().slice(0, 40) + '"');
    }
  }
  return bad;
}"""
# the agent's own words, taken from a real answer: a long name with no space in it
REAL = ("**What I couldn't check**\n- **Compliance status:** I couldn't read it. The caller or role isn't authorized to perform "
        "partnercentral:GetPartnerReportingData. This doesn't mean the account is non-compliant.")


@pytest.mark.parametrize("size", ["laptop", "desktop", "phone"])
def test_a_long_name_in_the_agents_words_stays_inside_its_card(browser, serve, size):
    s = serve("day5")
    s.ctx.db.add_note("2026-12", "ready", "2027-01-05T09:00:00+00:00", "s1", REAL)
    w, h = SIZES[size]
    page = browser.new_page(viewport={"width": w, "height": h})
    page.goto(f"{s.base}/close/2026-12")
    assert page.evaluate(INSIDE) == []
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    page.close()
