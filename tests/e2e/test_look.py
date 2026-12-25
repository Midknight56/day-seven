"""The look: seven day tiles, the time rule, the ledger table, the certificate with its seal, the three cards in a row.

Each test reads the real page in a headless browser. Words must be true for the state shown. Nothing may overlap,
clip or wrap badly at 1440, 1366 and 390 wide. Text keeps a contrast of 4.5 to 1 against its ground.
"""
import re

import pytest

from tests.e2e.conftest import Watch

SIZES = {"desktop": (1440, 900), "laptop": (1366, 768), "phone": (390, 844)}
# scenario, expected tile states for days 1 to 7 (the demo clock: built Jan 2, day5 Jan 5, filed Jan 3, sealed and missed Jan 9)
TILES = {
    "built": ["done", "today", "empty", "empty", "empty", "empty", "empty"],
    "day5": ["done", "done", "done", "done", "today", "empty", "empty"],
    "filed": ["done", "done", "today", "empty", "empty", "empty", "empty"],
    "sealed": ["done"] * 7,
    "missed": ["done"] * 7,
}
WORD = {"done": "CLOSED", "today": "TODAY", "empty": "Upcoming"}
SEAL = {"built": ("open", "DAY 7"), "empty": ("open", "DAY 7"), "day5": ("open", "DAY 7"), "cap": ("open", "DAY 7"),
        "filed": ("filed", "FILED"), "sealed": ("sealed", "SEALED"), "missed": ("missed", "MISSED")}
PAGES = [("built", "/close/2026-12"), ("empty", "/close/2026-12"), ("day5", "/"), ("day5", "/close/2026-12"), ("cap", "/close/2026-12"),
         ("filed", "/close/2026-12"), ("sealed", "/close/2026-12"), ("missed", "/close/2026-12"), ("filed", "/receipt/2026-12"),
         ("day5", "/receipt/2026-12"), ("sealed", "/"), ("day5", "/drill"), ("day5", "/close/2026-01"), ("day5", "/about")]


def open_page(browser, s, path, size):
    w, h = SIZES[size]
    page = browser.new_page(viewport={"width": w, "height": h})
    watch = Watch(page)
    page.goto(f"{s.base}{path}")
    return page, watch


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("scenario", list(TILES))
def test_tiles_show_the_right_word_for_each_day(browser, serve, scenario, size):
    s = serve(scenario)
    page, _ = open_page(browser, s, "/close/2026-12", size)
    assert page.locator("[data-testid^=day-box-]").count() == 7
    for n, state in enumerate(TILES[scenario], start=1):
        tile = page.get_by_test_id(f"day-box-{n}")
        assert tile.get_attribute("data-state") == state
        words = set(re.findall(r"[A-Za-z]+", tile.inner_text()))            # what the eye can read (hidden text is left out)
        if size == "phone" and state == "empty":                            # the word does not fit a tile at 360 px: the number and the dashed faded tile say it
            assert "upcoming" not in {w.lower() for w in words}, f"day {n}: {words}"
            continue
        assert WORD[state].lower() in {w.lower() for w in words}, f"day {n}: {words}"
        for other, word in WORD.items():
            if other != state:
                assert word.lower() not in {w.lower() for w in words}, f"day {n} shows {word} but is {state}"
    page.close()


TILE_FIT = """() => {
  const tiles = [...document.querySelectorAll('[data-testid^=day-box-]')], bad = [];
  const tops = new Set(tiles.map(t => Math.round(t.getBoundingClientRect().top)));
  if (tops.size !== 1) bad.push('the seven tiles are not in one row: ' + [...tops]);
  for (const t of tiles) {
    const tr = t.getBoundingClientRect(), id = t.dataset.testid;
    if (t.scrollWidth > t.clientWidth + 1 || t.scrollHeight > t.clientHeight + 1) bad.push(id + ': content is clipped');
    const parts = [...t.querySelectorAll('span')].filter(e => e.offsetParent !== null && e.textContent.trim());
    for (const e of parts) {
      const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
      if (r.left < tr.left - 0.5 || r.right > tr.right + 0.5 || r.top < tr.top - 0.5 || r.bottom > tr.bottom + 0.5) bad.push(id + ': "' + e.textContent.trim() + '" sticks out of its tile');
      if (parseFloat(cs.fontSize) < 10) bad.push(id + ': "' + e.textContent.trim() + '" is under 10px');
      const lines = Math.round(e.offsetHeight / (parseFloat(cs.lineHeight) || parseFloat(cs.fontSize) * 1.2));   // the layout height: a tilt does not count
      if (lines > 1) bad.push(id + ': "' + e.textContent.trim() + '" wraps onto ' + lines + ' lines');
    }
    for (let i = 0; i < parts.length; i++) for (let j = i + 1; j < parts.length; j++) {
      const a = parts[i].getBoundingClientRect(), b = parts[j].getBoundingClientRect();
      if (a.left < b.right - 0.5 && b.left < a.right - 0.5 && a.top < b.bottom - 0.5 && b.top < a.bottom - 0.5) bad.push(id + ': "' + parts[i].textContent.trim() + '" overlaps "' + parts[j].textContent.trim() + '"');
    }
  }
  return bad;
}"""


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("scenario", list(TILES))
def test_tiles_fit_in_one_row_and_nothing_overlaps_or_wraps(browser, serve, scenario, size):
    s = serve(scenario)
    page, _ = open_page(browser, s, "/close/2026-12", size)
    assert page.evaluate(TILE_FIT) == []
    page.close()


@pytest.mark.parametrize("size", SIZES)
def test_tiles_are_large_on_a_desktop_and_still_a_row_on_a_phone(browser, serve, size):
    s = serve("day5")
    page, _ = open_page(browser, s, "/close/2026-12", size)
    box = page.get_by_test_id("day-box-5").bounding_box()
    if size == "phone":
        assert box["width"] >= 40
    else:
        assert box["width"] >= 90 and box["height"] >= 90, box
    page.close()


def marker_error(page, s):
    """How far (in px) the red marker is from where the clock says it should be on the rule."""
    from day_seven.web.app import lock_info
    rule, marker = page.get_by_test_id("lock-rule"), page.get_by_test_id("lock-marker")
    progress = float(rule.get_attribute("data-progress"))
    assert progress == pytest.approx(lock_info("2026-12", s.ctx.now())["progress"], abs=0.001)
    rb, mb = rule.bounding_box(), marker.bounding_box()
    return progress, abs(mb["x"] + mb["width"] / 2 - (rb["x"] + rb["width"] * progress))


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("scenario", ["day5", "built", "filed", "sealed"])
def test_time_rule_has_a_red_marker_where_the_clock_is(browser, serve, scenario, size):
    s = serve(scenario)
    page, _ = open_page(browser, s, "/close/2026-12", size)
    progress, error = marker_error(page, s)
    assert error <= 1.5, (error, progress)
    rb, mb = page.get_by_test_id("lock-rule").bounding_box(), page.get_by_test_id("lock-marker").bounding_box()
    assert rb["height"] <= 4 and mb["height"] >= 12                       # a thin rule, a taller marker
    assert re.search(r"\d+ hours? to the lock|Locked\.", page.get_by_test_id("hours-left").inner_text())
    page.close()


@pytest.mark.parametrize("size", ["desktop", "laptop"])
def test_shares_table_is_a_ledger_with_a_double_rule_above_total(browser, serve, size):
    s = serve("day5")
    page, _ = open_page(browser, s, "/close/2026-12", size)
    cells = page.locator("table.ledger[data-testid=rows] tbody tr:not(.total) td.num")
    assert cells.count() == 18                                             # usage, share and last month for five rows and the row for usage with no deal
    assert page.evaluate("() => [...document.querySelectorAll('td.num, th.num')].every(e => getComputedStyle(e).textAlign === 'right')")
    usage = page.locator("table.ledger[data-testid=rows] tbody tr:not(.total) td[data-label='Usage USD']").all_inner_texts()
    assert usage == ["12,840.55", "8,120.10", "4,390.00", "2,210.75", "960.20", "1,480.40"]
    assert page.get_by_test_id("total-usage").inner_text() == "30,002.00"
    rights = page.evaluate("""() => { const col = [...document.querySelectorAll("table[data-testid=rows] td[data-label='Usage USD']")];
                                      return col.map(e => { const r = document.createRange(); r.selectNodeContents(e); return Math.round(r.getBoundingClientRect().right * 10) / 10; }); }""")
    assert max(rights) - min(rights) <= 0.6, rights                         # the figures line up on the right edge
    style = page.evaluate("() => { const t = getComputedStyle(document.querySelector('tr.total td.num')); return [t.borderTopStyle, parseFloat(t.borderTopWidth)]; }")
    assert style[0] == "double" and style[1] >= 3
    assert page.evaluate("() => getComputedStyle(document.querySelector('td.num')).fontVariantNumeric.includes('tabular-nums')")
    page.close()


def test_shares_figures_have_commas_on_the_phone_too(browser, serve):
    s = serve("day5")
    page, _ = open_page(browser, s, "/close/2026-12", "phone")
    assert page.get_by_test_id("total-usage").inner_text() == "30,002.00"
    page.close()


@pytest.mark.parametrize("scenario", list(SEAL))
def test_seal_words_are_true_for_the_state(browser, serve, scenario):
    s = serve(scenario)
    page, _ = open_page(browser, s, "/close/2026-12", "desktop")
    seal = page.get_by_test_id("seal")
    kind, main = SEAL[scenario]
    assert seal.get_attribute("data-seal") == kind
    assert seal.locator(".seal-main").inner_text() == main
    if scenario != "sealed":
        assert "SEALED" not in seal.inner_text()
    if scenario not in ("filed", "sealed"):
        assert page.get_by_test_id("stamp").count() == 0
    page.close()


SEAL_CLEAR = """() => {
  const seal = document.querySelector('[data-testid=seal]'); if (!seal) return ['no seal'];
  const sr = seal.getBoundingClientRect(), cert = seal.closest('[data-testid=certificate]').getBoundingClientRect(), bad = [];
  if (sr.left < cert.left || sr.right > cert.right || sr.top < cert.top - 40) bad.push('the seal leaves the certificate');
  const walker = document.createTreeWalker(seal.closest('[data-testid=certificate]'), NodeFilter.SHOW_TEXT);
  let n;
  while ((n = walker.nextNode())) {
    if (!n.textContent.trim() || seal.contains(n)) continue;
    const range = document.createRange(); range.selectNodeContents(n);
    for (const r of range.getClientRects()) {
      if (r.width > 0 && r.left < sr.right && r.right > sr.left && r.top < sr.bottom && r.bottom > sr.top) bad.push('the seal covers "' + n.textContent.trim().slice(0, 30) + '"');
    }
  }
  for (const e of seal.querySelectorAll('span')) if (e.scrollWidth > e.clientWidth + 1) bad.push('seal text is cut: ' + e.textContent);
  return bad;
}"""


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("scenario", ["built", "day5", "cap", "filed", "sealed", "missed"])
def test_the_seal_does_not_cover_text(browser, serve, scenario, size):
    s = serve(scenario)
    page, _ = open_page(browser, s, "/close/2026-12", size)
    assert page.evaluate(SEAL_CLEAR) == []
    page.close()


@pytest.mark.parametrize("size", ["desktop", "laptop"])
def test_certificate_stands_at_the_right_of_the_table(browser, serve, size):
    s = serve("day5")
    page, _ = open_page(browser, s, "/close/2026-12", size)
    cert, shares, tiles = (page.get_by_test_id(t).bounding_box() for t in ("certificate", "shares-card", "day-boxes"))
    assert cert["x"] >= shares["x"] + shares["width"] - 1
    assert abs(cert["y"] - tiles["y"]) <= 6                                  # it starts level with the day tiles
    assert page.get_by_test_id("certificate").locator("h2").inner_text() == "Waiting for approval"
    assert "lock at the end of Day 7" in page.get_by_test_id("certificate").inner_text()
    page.close()


def test_certificate_comes_after_the_rest_on_a_phone(browser, serve):
    s = serve("day5")
    page, _ = open_page(browser, s, "/close/2026-12", "phone")
    cert, shares = page.get_by_test_id("certificate").bounding_box(), page.get_by_test_id("shares-card").bounding_box()
    assert cert["y"] > shares["y"] + shares["height"]
    assert abs(cert["x"] - shares["x"]) <= 1 and abs(cert["width"] - shares["width"]) <= 1
    page.close()


@pytest.mark.parametrize("size", ["desktop", "laptop"])
def test_findings_agent_and_next_step_sit_in_one_row(browser, serve, size):
    s = serve("day5")
    page, _ = open_page(browser, s, "/close/2026-12", size)
    boxes = [page.get_by_test_id(t).bounding_box() for t in ("card-findings", "agent-panel", "next-step")]
    assert len({round(b["y"]) for b in boxes}) == 1, boxes
    assert boxes[0]["x"] + boxes[0]["width"] <= boxes[1]["x"] and boxes[1]["x"] + boxes[1]["width"] <= boxes[2]["x"]
    table = page.get_by_test_id("shares-card").bounding_box()
    assert boxes[0]["y"] >= table["y"] + table["height"]
    assert page.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    page.close()


def test_the_three_cards_stack_on_a_phone(browser, serve):
    s = serve("day5")
    page, _ = open_page(browser, s, "/close/2026-12", "phone")
    boxes = [page.get_by_test_id(t).bounding_box() for t in ("card-findings", "agent-panel", "next-step")]
    assert boxes[0]["y"] < boxes[1]["y"] < boxes[2]["y"] and len({round(b["x"]) for b in boxes}) == 1
    page.close()


@pytest.mark.parametrize("size", ["desktop", "laptop"])
def test_header_has_a_line_under_the_name_and_the_close_month_beside_the_links(browser, serve, size):
    s = serve("day5")
    page, _ = open_page(browser, s, "/close/2026-12", size)
    brand = page.get_by_test_id("brand").bounding_box()
    sub = page.get_by_test_id("brand-sub")
    assert sub.inner_text() == "Cloud Partner Ledger"
    assert sub.bounding_box()["y"] >= brand["y"] + 20
    chip, home, drill = (page.get_by_test_id(t).bounding_box() for t in ("close-month", "nav-home", "nav-drill"))
    assert page.get_by_test_id("close-month").inner_text() == "Close for 2026-12"
    assert abs((chip["y"] + chip["height"] / 2) - (home["y"] + home["height"] / 2)) <= 8
    assert chip["x"] + chip["width"] <= home["x"] < drill["x"]
    page.close()


def test_close_month_box_is_a_link_only_when_there_is_a_close(browser, serve):
    s = serve("day5")
    page, _ = open_page(browser, s, "/drill", "desktop")
    assert page.get_by_test_id("close-month").count() == 0                   # the drill is about no month
    page.goto(f"{s.base}/")
    assert page.get_by_test_id("close-month").get_attribute("href") == "/close/2026-12"
    page.close()


@pytest.mark.parametrize("size", ["desktop", "phone"])
@pytest.mark.parametrize("scenario,path", PAGES, ids=[f"{s}{p}" for s, p in PAGES])
def test_every_page_loads_nothing_from_outside_and_its_fonts_load(browser, serve, scenario, path, size):
    s = serve(scenario)
    w, h = SIZES[size]
    page = browser.new_page(viewport={"width": w, "height": h})
    outside = []
    def guard(route):
        if route.request.url.startswith(s.base):
            route.continue_()
        else:
            outside.append(route.request.url); route.abort()
    page.route("**/*", guard)
    page.goto(f"{s.base}{path}")
    page.evaluate("document.fonts.ready")
    assert outside == []
    faces = page.evaluate("() => [...document.fonts].map(f => [f.family.replace(/\"/g, ''), f.status])")
    assert faces, "no font face is declared"
    assert any(f == "Source Serif 4" and st == "loaded" for f, st in faces), faces
    assert any(f == "Source Sans 3" and st == "loaded" for f, st in faces), faces
    assert page.evaluate("() => getComputedStyle(document.querySelector('h2, h1')).fontFamily").startswith("\"Source Serif 4\"")
    page.close()


CONTRAST = """() => {
  const parse = c => { const m = c.match(/rgba?\\(([^)]+)\\)/); const p = m[1].split(/[ ,\\/]+/).filter(Boolean).map(Number); return {r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1}; };
  const lin = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
  const lum = c => 0.2126 * lin(c.r) + 0.7152 * lin(c.g) + 0.0722 * lin(c.b);
  const over = (top, bottom) => ({r: top.r * top.a + bottom.r * (1 - top.a), g: top.g * top.a + bottom.g * (1 - top.a), b: top.b * top.a + bottom.b * (1 - top.a), a: 1});
  const ground = el => { const stack = []; for (let e = el; e; e = e.parentElement) { const c = parse(getComputedStyle(e).backgroundColor); if (c.a > 0) { stack.push(c); if (c.a === 1) break; } }
                         let base = {r: 255, g: 255, b: 255, a: 1}; for (const c of stack.reverse()) base = over(c, base); return base; };
  const bad = []; let measured = 0, lowest = 99, lowestText = '';
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); let n;
  while ((n = walker.nextNode())) {
    const t = n.textContent.trim(); const el = n.parentElement;
    if (!t || !el || el.closest('script, style, noscript')) continue;
    if (!(el.offsetWidth || el.offsetHeight || el.getClientRects().length)) continue;
    const cs = getComputedStyle(el);
    if (cs.visibility === 'hidden' || el.closest('button:disabled, input:disabled')) continue;
    let op = 1; for (let e = el; e; e = e.parentElement) op *= parseFloat(getComputedStyle(e).opacity);
    const fg = parse(cs.color); const bg = ground(el); const fgo = over({...fg, a: fg.a * op}, bg);
    const l1 = lum(fgo), l2 = lum(bg), ratio = (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
    measured++;
    if (ratio < lowest) { lowest = ratio; lowestText = t.slice(0, 24); }
    if (ratio < 4.5) bad.push(ratio.toFixed(2) + ' "' + t.slice(0, 24) + '" in ' + el.tagName + '.' + el.className);
  }
  return {bad, measured, lowest, lowestText};
}"""
CONTRAST_SEEN = {"measured": 0}


@pytest.mark.parametrize("size", ["desktop", "phone"])
@pytest.mark.parametrize("scenario,path", PAGES, ids=[f"{s}{p}" for s, p in PAGES])
def test_text_keeps_a_contrast_of_4_5_to_1(browser, serve, scenario, path, size):
    s = serve(scenario)
    if path == "/close/2026-12":
        s.ctx.db.add_note("2026-12", "ready", "2027-01-05T09:00:00+00:00", "s1", "- **Listings:** 0 found\n- second")
    page, _ = open_page(browser, s, path, size)
    result = page.evaluate(CONTRAST)
    CONTRAST_SEEN["measured"] += result["measured"]
    assert result["measured"] > 5, "the test measured almost nothing"
    assert result["bad"] == [], f"{path} at {size}: {result['bad']}"
    page.close()


@pytest.fixture
def showcase(monkeypatch):
    monkeypatch.setenv("DAYSEVEN_SHOWCASE", "1")


@pytest.mark.parametrize("scenario,path", [("day5", "/"), ("day5", "/close/2026-12"), ("filed", "/close/2026-12"), ("filed", "/receipt/2026-12"), ("day5", "/drill"), ("day5", "/about")])
def test_showcase_pages_never_say_fictional_or_demo_and_carry_no_label(browser, serve, showcase, scenario, path):
    s = serve(scenario)
    page, _ = open_page(browser, s, path, "desktop")
    visible = page.inner_text("body")
    assert not re.search(r"fictional|demo", page.content(), flags=re.I)
    if path == "/about":
        assert "The customer names on these pages are invented." in visible
    else:
        assert "invented" not in visible                                  # a label on a work page would show in every picture
        assert "Harbour Loom Textiles" in visible or "close" not in path
    page.close()


@pytest.mark.parametrize("size", ["desktop", "phone"])
@pytest.mark.parametrize("scenario,path", [("day5", "/"), ("day5", "/close/2026-12"), ("filed", "/receipt/2026-12"), ("day5", "/drill"), ("day5", "/about")])
def test_every_page_has_a_footer_link_to_the_about_page(browser, serve, scenario, path, size):
    s = serve(scenario)
    page, _ = open_page(browser, s, path, size)
    link = page.get_by_test_id("about-link")
    assert link.inner_text() == "About" and link.get_attribute("href") == "/about"
    box, vw = link.bounding_box(), SIZES[size][0]
    assert box["height"] >= 43.5 and box["width"] >= 43.5 and box["x"] >= 16 and vw - (box["x"] + box["width"]) >= 16
    page.close()


def test_the_about_link_opens_the_about_page(browser, serve):
    s = serve("day5")
    page, _ = open_page(browser, s, "/close/2026-12", "desktop")
    page.get_by_test_id("about-link").click()
    page.wait_for_selector("[data-testid=about]")
    assert "closes the monthly AWS revenue split" in page.get_by_test_id("about").inner_text()
    page.close()


WAX = """() => {
  const s = document.querySelector('[data-testid=seal]'); const cs = getComputedStyle(s);
  const b = getComputedStyle(s, '::before'), a = getComputedStyle(s, '::after'), w = getComputedStyle(s.parentElement);
  return {clip: cs.clipPath, before: b.content, bshadow: b.boxShadow, after: a.content, aimg: a.backgroundImage, wrapFilter: w.filter};
}"""


@pytest.mark.parametrize("scenario", ["day5", "filed", "sealed"])
def test_the_seal_reads_as_wax(browser, serve, scenario):
    s = serve(scenario)
    page, _ = open_page(browser, s, "/close/2026-12", "desktop")
    info = page.evaluate(WAX)
    assert info["clip"].startswith("path("), f"the edge is not an uneven blob: {info['clip'][:40]}"
    assert info["clip"].count("C") >= 12, "the edge needs many curves to look uneven"
    assert info["before"] != "none" and "inset" in info["bshadow"], "no pressed inner ring"
    assert info["after"] != "none" and "radial-gradient" in info["aimg"], "no soft highlight"
    assert "drop-shadow" in info["wrapFilter"], "no shadow under the seal"
    page.close()


@pytest.mark.parametrize("scenario", ["day5", "filed", "sealed", "missed"])
def test_wax_seal_text_keeps_its_contrast_on_the_darkest_and_lightest_wax(browser, serve, scenario):
    """The wax goes from --seal-hi to --seal-deep. The words must read on both ends."""
    s = serve(scenario)
    page, _ = open_page(browser, s, "/close/2026-12", "desktop")
    ratios = page.evaluate("""() => {
      const root = getComputedStyle(document.documentElement), seal = document.querySelector('[data-testid=seal]');
      const hex = n => root.getPropertyValue(n).trim(), fg = getComputedStyle(seal.querySelector('.seal-main')).color;
      const lin = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
      const lum = c => { const m = c.match(/\\d+(\\.\\d+)?/g).map(Number); return 0.2126 * lin(m[0]) + 0.7152 * lin(m[1]) + 0.0722 * lin(m[2]); };
      const toRgb = h => 'rgb(' + [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16)).join(',') + ')';
      return ['--seal-hi', '--seal', '--seal-deep'].map(n => { const a = lum(fg), b = lum(toRgb(hex(n))); return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05); });
    }""")
    assert min(ratios) >= 4.5, ratios
    page.close()


def test_table_total_note_and_the_top_of_the_three_cards_are_in_view_at_1440_by_900(browser, serve):
    for scenario in ("day5", "filed"):
        s = serve(scenario)
        page, _ = open_page(browser, s, "/close/2026-12", "desktop")
        assert page.evaluate("window.scrollY") == 0
        bottoms = page.evaluate("""() => ({total: document.querySelector('tr.total').getBoundingClientRect().bottom,
            note: document.querySelector('[data-testid=unattributed-line]').getBoundingClientRect().bottom,
            cards: [...document.querySelectorAll('[data-testid=trio] > .card > h2')].map(e => e.getBoundingClientRect().bottom)})""")
        assert bottoms["total"] <= 900 and bottoms["note"] <= 900, bottoms
        assert bottoms["cards"] and all(b <= 900 for b in bottoms["cards"]), bottoms
        page.close()


def test_table_and_total_are_in_view_in_a_window_of_1264_by_800(browser, serve):
    # Was 1264 by 710 before the sheet got its sixth row (usage with no deal, 24 Dec 2026): that row is 73 px high, so the window grew by 90.

    s = serve("day5")
    page = browser.new_page(viewport={"width": 1264, "height": 800})
    page.goto(f"{s.base}/close/2026-12")
    bottoms = page.evaluate("""() => ({total: document.querySelector('tr.total').getBoundingClientRect().bottom,
        note: document.querySelector('[data-testid=unattributed-line]').getBoundingClientRect().bottom})""")
    assert bottoms["total"] <= 800 and bottoms["note"] <= 800, bottoms
    assert page.evaluate("parseFloat(getComputedStyle(document.body).fontSize)") >= 16     # the text did not shrink
    assert page.evaluate("parseFloat(getComputedStyle(document.querySelector('td')).fontSize)") >= 15
    page.close()


CORNERS = """() => {
  const f = document.querySelector('[data-testid=certificate] .cert-frame'), bad = [];
  for (const which of ['::before', '::after']) { const c = getComputedStyle(f, which).clipPath; if (!c.startsWith('polygon(')) bad.push(which + ' has no notched corner: ' + c); }
  for (const e of f.querySelectorAll('button, input, a')) {
    if (e.offsetParent === null) continue;
    e.scrollIntoView({block: 'center'});      // a point outside the window answers null
    const r = e.getBoundingClientRect(), hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    if (!(hit === e || e.contains(hit))) bad.push('the frame covers ' + (e.getAttribute('data-testid') || e.textContent.trim()));
  }
  return bad;
}"""


@pytest.mark.parametrize("size", ["desktop", "phone"])
@pytest.mark.parametrize("scenario", ["day5", "filed", "sealed"])
def test_the_certificate_frame_has_notched_corners_and_covers_no_control(browser, serve, scenario, size):
    s = serve(scenario)
    page, _ = open_page(browser, s, "/close/2026-12", size)
    assert page.evaluate(CORNERS) == []
    page.close()
