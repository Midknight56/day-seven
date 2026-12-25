"""Phone repairs (25 Dec 2026): words stay inside their boxes, the receipt facts read as one line each, no empty label pushes text to the right,
and the close chip before a close exists leads somewhere."""
import pytest

from tests.e2e.conftest import Watch

WIDTHS = (360, 390, 412)
WORD_PAGES = [("none", "/"), ("day5", "/"), ("built", "/close/2026-12"), ("cap", "/close/2026-12"), ("filed", "/close/2026-12"),
              ("filed", "/receipt/2026-12"), ("sealed", "/"), ("day5", "/drill"), ("day5", "/about")]

WORDS_IN_BOXES = """() => {
  const out = [], seen = new Set();
  const boxes = document.querySelectorAll('.day-box, button, .button, header.top nav a, .close-chip, .badge, .stamp');
  for (const el of boxes) {
    const b = el.getBoundingClientRect();
    if (!b.width) continue;
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    for (let t = walker.nextNode(); t; t = walker.nextNode()) {
      if (!t.textContent.trim()) continue;
      const p = t.parentElement.getBoundingClientRect();
      if (p.width <= 1.5 || p.height <= 1.5) continue;            // words kept for screen readers only
      const r = document.createRange(); r.selectNodeContents(t);
      for (const q of r.getClientRects()) {
        const l = q.left - b.left, g = b.right - q.right;
        if (l < 1 || g < 1) {
          const k = (el.className || el.tagName) + '|' + t.textContent.trim().slice(0, 20) + ' left ' + l.toFixed(1) + ' right ' + g.toFixed(1);
          if (!seen.has(k)) { seen.add(k); out.push(k); }
        }
      }
    }
  }
  return out;
}"""


@pytest.mark.parametrize("width", WIDTHS)
@pytest.mark.parametrize("scenario,path", WORD_PAGES, ids=[f"{s}{p}" for s, p in WORD_PAGES])
def test_every_word_has_one_pixel_inside_its_box(browser, serve, scenario, path, width):
    s = serve(scenario)
    page = browser.new_page(viewport={"width": width, "height": 844})
    page.goto(f"{s.base}{path}")
    bad = page.evaluate(WORDS_IN_BOXES)
    page.close()
    assert bad == [], f"{path} at {width}: {bad}"


def test_the_word_measure_can_fail(browser, serve):
    s = serve("day5")
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.goto(f"{s.base}/")
    # the old shape: "Upcoming" shown in full at the desktop size
    page.add_style_tag(content=".day-box[data-state=empty] .day-cap { display: block !important; position: static !important; width: auto !important; height: auto !important; margin: 0 !important; "
                               "clip: auto !important; overflow: visible !important; font-size: 14px !important; letter-spacing: .1em !important; }")
    assert page.evaluate(WORDS_IN_BOXES) != []
    page.close()


def test_receipt_facts_read_as_label_left_and_one_value_on_a_phone(browser, serve):
    s = serve("filed")
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.goto(f"{s.base}/receipt/2026-12")
    rows = page.evaluate("""() => [...document.querySelectorAll('[data-testid=facts] tr')].map(tr => {
      const [a, b] = tr.children, row = tr.getBoundingClientRect(), r = document.createRange();
      r.selectNodeContents(a);
      return {label: a.textContent.trim(), labelLeft: r.getBoundingClientRect().left - row.left, valueDisplay: getComputedStyle(b).display,
              labelBefore: getComputedStyle(a, '::before').content, valueBefore: getComputedStyle(b, '::before').content};
    })""")
    page.close()
    assert len(rows) == 6
    for r in rows:
        assert r["labelLeft"] < 24, r
        assert r["valueDisplay"] != "flex", r
        assert r["labelBefore"] in ("none", "normal", '""') or r["labelBefore"] is None, r


def test_receipt_value_with_a_typed_name_stays_in_one_piece(browser, serve):
    s = serve("filed")
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.goto(f"{s.base}/receipt/2026-12")
    pieces = page.evaluate("""() => { const td = [...document.querySelectorAll('[data-testid=facts] tr')].find(t => t.textContent.includes('Approved by')).children[1];
      return {display: getComputedStyle(td).display, kids: td.childElementCount, text: td.textContent.trim()}; }""")
    page.close()
    assert pieces["display"] != "flex" and "at 2027-" in pieces["text"], pieces


@pytest.mark.parametrize("scenario,path", [("filed", "/close/2026-12"), ("filed", "/"), ("sealed", "/")], ids=["close", "months-filed", "months-sealed"])
def test_no_empty_label_pushes_a_cell_to_the_right(browser, serve, scenario, path):
    if True:
        s = serve(scenario)
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.goto(f"{s.base}{path}")
        bad = page.evaluate("""() => [...document.querySelectorAll('table.ledger td')].filter(td => td.offsetParent !== null && td.textContent.trim()).flatMap(td => {
          const before = getComputedStyle(td, '::before').content, row = td.parentElement.getBoundingClientRect(), r = document.createRange();
          r.selectNodeContents(td);
          const left = r.getBoundingClientRect().left - row.left;
          const empty = before === '""' || before === 'none' || before === 'normal';
          return (empty && left > 24 && !td.closest('.fields')) ? [td.textContent.trim().slice(0, 20) + ' at ' + Math.round(left)] : [];
        })""")
        page.close()
        assert bad == [], f"{path}: {bad}"


def test_total_is_on_the_left_in_bold_on_a_phone(browser, serve):
    s = serve("built")
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.goto(f"{s.base}/close/2026-12")
    info = page.evaluate("""() => { const td = document.querySelector('tr.total td'), row = td.parentElement.getBoundingClientRect(), r = document.createRange();
      r.selectNodeContents(td); return {left: r.getBoundingClientRect().left - row.left, weight: getComputedStyle(td).fontWeight, text: td.textContent.trim()}; }""")
    page.close()
    assert info["text"] == "Total" and info["left"] < 24 and int(info["weight"]) >= 600, info


def test_the_stamp_cell_has_a_label_on_a_phone(browser, serve):
    s = serve("filed")
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.goto(f"{s.base}/")
    label = page.evaluate("() => document.querySelector('[data-testid=stamp-2026-12]').parentElement.getAttribute('data-label')")
    page.close()
    assert label == "Stamp"


def test_the_close_chip_before_a_close_exists_leads_to_the_build_card(browser, serve):
    s = serve("none")
    page = browser.new_page(viewport={"width": 1280, "height": 800})
    watch = Watch(page)
    page.goto(f"{s.base}/")
    chip = page.locator("[data-testid=close-month]")
    assert chip.evaluate("e => e.tagName") == "A"
    assert chip.get_attribute("href") == "#build-h"
    chip.click()
    assert page.evaluate("location.hash") == "#build-h"
    assert page.locator("#build-h").inner_text() == "Build a close"
    assert [e for e in watch.errors if "404" not in e] == []
    page.close()


def test_the_not_found_page_has_the_build_card_so_its_chip_stays_on_the_page(browser, serve):
    s = serve("day5")
    page = browser.new_page(viewport={"width": 1280, "height": 800})
    page.goto(f"{s.base}/close/2026-01")           # a month with no close: the page is the Months page with a 404 status
    chip = page.locator("[data-testid=close-month]")
    assert chip.evaluate("e => e.tagName") == "A" and chip.get_attribute("href") == "#build-h"
    assert page.locator("#build-h").count() == 1
    page.close()
