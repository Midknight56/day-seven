"""Build try-it/: a recorded walk through one month of Day Seven that opens from its own files.

    python tools/build_try_it.py [folder]        default folder: try-it

Every page is the app's own page, saved from the app running on the in memory copy of the Partner Central service with the
showcase switch on. Links and forms are pointed at the saved pages. A control that is not part of the walk is switched off.
The folder needs no login, no AWS account and no network: all paths are relative, fonts and styles are in it.
"""
from __future__ import annotations

import re
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
WEB = ROOT / "src" / "day_seven" / "web"
MONTH = "2026-12"
PORT = 8766
REPO_URL = "https://github.com/Midknight56/day-seven"
WALK_DAY = datetime(2027, 1, 5, 9, 0, tzinfo=timezone.utc)      # one clock: day 5, until the month is filed
SAMPLE_FILE = "usage-2026-12.csv"

# step, file, scenario, extra, path, primary form (a fragment of its action), words of the walk
STEPS = [
    (1, "index.html", "none", None, "/", "/build",
     "It is day 5 of 7. Last month has no close yet, and the page counts the hours to the lock. Press Build the close."),
    (2, "step-2.html", "built", None, f"/close/{MONTH}", "/check",
     "The sheet is built: a share for each customer, to a hundredth of a percent. Then a person exports the sheet as a workbook (dayseven sheet export 2026-12 close.xlsx), types 65 percent for one share and reads it back (dayseven sheet import 2026-12 close.xlsx). Press Check this close."),
    (3, "step-3.html", "cap", None, f"/close/{MONTH}", "/check",
     "The total is over 100 percent, so Approve stays off. The share is fixed in the sheet. Press Check this close again."),
    (4, "step-4.html", "built", "checked", f"/close/{MONTH}", "/send",
     "Eleven checks found nothing that blocks the close. Press Send for approval."),
    (5, "step-5.html", "day5", None, f"/close/{MONTH}", "/approve",
     "This step waits for a person. Type your name and the month 2026-12, then press Approve."),
    (6, "step-6.html", "filed", None, f"/close/{MONTH}", None,
     "Day Seven files the shares, up to 250 in one batch, and reads each result. The seal reads FILED. Open the receipt."),
    (7, "step-7.html", "filed", None, f"/receipt/{MONTH}", None,
     "The receipt lists each share, its evidence file and the time."),
    (8, "step-8.html", "sealed", None, f"/close/{MONTH}", None,
     "Day 7 has ended. Day Seven seals the month and stops every change to it."),
    (9, "step-9.html", "sealed", None, "/", None,
     "Back on the months page, the month carries its red SEALED stamp. That is the whole walk."),
]
LAST = len(STEPS)
EXTRA = [("drill.html", "day5", "/drill"), ("about.html", "day5", "/about")]
NOTE = ('<section class="card about walk-about" aria-labelledby="walk-h" data-testid="walk-about"><h3 id="walk-h">About this page</h3>'
        "<p>This is a recorded walk through one month of Day Seven. It is not the running app. Every page here was saved from the app, "
        "and the buttons that are not part of the walk are switched off. The full app, its code and its tests are in <a href=\"" + REPO_URL + "\">the repository</a>.</p>"
        "<p>The customer names on these pages are invented. Nothing on this page leaves your computer: it opens from its own files.</p>"
        '<p><a class="button" href="index.html" data-testid="walk-start">Start the walk</a></p></section>')

WALK_CSS = """
/* the recorded walk bar. Only the named values of the app are used. */
.walk { margin: 0 0 var(--gap); padding: 12px 16px; border: 2px solid var(--ink); border-radius: var(--radius); background: var(--card);
  box-shadow: var(--shadow-card); display: flex; flex-wrap: wrap; gap: 12px; align-items: center; justify-content: space-between; }
.walk p { margin: 0; flex: 1 1 360px; }
.walk .count { font-family: var(--font-serif); font-weight: 700; }
.walk-nav { display: flex; gap: 12px; }
.walk-nav a, .walk-nav span { display: inline-flex; align-items: center; min-height: 44px; padding: 8px 16px; border: 2px solid var(--ink);
  border-radius: var(--radius-sm); text-decoration: none; font-weight: 600; }
.walk-nav a.next { background: var(--ink); color: var(--on-ink); }
.walk-nav span.off { border-color: var(--off-edge); color: var(--off-text); background: var(--off-bg); }
"""
WALK_JS = """// The approval step: no name, no approval. The messages are the app's own words. The name goes on the later pages as text, never as markup.
function walkName() {
  var asked = new URLSearchParams(location.search).get("approver");
  var kept = null;
  try { kept = sessionStorage.getItem("dayseven-approver"); } catch (e) { kept = null; }
  return (asked || kept || "").slice(0, 60);
}
document.addEventListener("DOMContentLoaded", function () {
  var name = walkName();
  if (!name) return;
  document.querySelectorAll("[data-walk-name]").forEach(function (node) { node.textContent = name; });   // textContent: a name is put in as text
  document.querySelectorAll('a[href^="step-"]').forEach(function (link) {
    if (link.getAttribute("href").indexOf("?") < 0) link.setAttribute("href", link.getAttribute("href") + "?approver=" + encodeURIComponent(name));
  });
});
document.addEventListener("submit", function (event) {
  var form = event.target;
  if (!form.matches || !form.matches("form[data-walk-approve]")) return;
  event.preventDefault();
  var name = (form.querySelector("[name=approver]").value || "").trim().slice(0, 60);
  var month = (form.querySelector("[name=confirm_month]").value || "").trim();
  var wanted = form.getAttribute("data-walk-approve");
  var message = !name ? "Say who approves. The name cannot be empty." : (month !== wanted ? "To approve, type the month exactly: " + wanted : "");
  var old = document.querySelector("[data-testid=error]");
  if (old) old.remove();
  if (message) {
    var banner = document.createElement("div");
    banner.className = "banner"; banner.setAttribute("role", "alert"); banner.setAttribute("data-testid", "error");
    banner.textContent = message;
    form.parentNode.insertBefore(banner, form);
    return;
  }
  try { sessionStorage.setItem("dayseven-approver", name); } catch (e) { /* the page address carries the name as well */ }
  location.href = "step-6.html?approver=" + encodeURIComponent(name);
});
// Show the whole name of a chosen file, and bring a page back from the browser's memory in its first state.
document.addEventListener("change", function (event) {
  var input = event.target;
  if (!(input instanceof HTMLInputElement) || !input.dataset.nameTarget) return;
  var out = document.getElementById(input.dataset.nameTarget);
  if (out) out.textContent = input.files && input.files.length ? "Chosen: " + input.files[0].name : "No file chosen.";
});
"""


def render(scenario: str, extra: str | None, path: str) -> str:
    """The app's own page for a state, as html text."""
    from fastapi.testclient import TestClient

    from day_seven import close, demo
    from day_seven.web.app import create_app
    root = Path(tempfile.mkdtemp(prefix="dayseven-tryit-"))
    ctx = demo.build_world(root, demo.ManualClock(datetime(2026, 12, 3, 12, tzinfo=timezone.utc)), showcase=True)
    if scenario == "none":
        ctx.now.t = WALK_DAY
    else:
        demo.seed_scenario(ctx, scenario, at=WALK_DAY)
    if extra == "checked":
        close.check(ctx, MONTH)
    drill = root / "drill"
    drill.mkdir()
    shutil.copy(ROOT / "drill" / "results.json", drill / "results.json")
    client = TestClient(create_app(ctx, port=PORT, drill_results=drill / "results.json"), base_url=f"http://127.0.0.1:{PORT}")
    reply = client.get(path)
    assert reply.status_code == 200, (scenario, path, reply.status_code)
    return reply.text


def months_file(step: int) -> str:
    return "index.html" if step <= 7 else f"step-{LAST}.html"


def close_file(step: int) -> str:
    return {1: "step-2.html", 9: "step-8.html"}.get(step, f"step-{step}.html")


def links(html: str, step: int) -> str:
    """Point every link of the app at a saved page."""
    mapping = {"/": months_file(step), "/drill": "drill.html", "/about": "about.html", f"/close/{MONTH}": close_file(step),
               f"/receipt/{MONTH}": "step-7.html", "/static/app.css": "assets/app.css", "/static/app.js": "assets/walk.js"}
    if step == 7:
        mapping[f"/close/{MONTH}"] = "step-6.html"

    def one(m):
        attr, url = m.group(1), m.group(2)
        if url.startswith("#"):
            return m.group(0)
        if url not in mapping:
            raise ValueError(f"A link the walk does not know: {url}")
        return f'{attr}="{mapping[url]}"'
    return re.sub(r'\b(href|src)="([^"]*)"', one, html)


def forms(html: str, step: int, primary: str | None, step_file: str) -> str:
    """The walk's own button is a plain link to the next page. Every other control of the page is switched off."""
    nxt = STEPS[step][1] if step < LAST else "index.html"

    def disable(inner: str) -> str:
        def add(m):
            tag = m.group(0)
            if " disabled" in tag:
                return tag
            return tag[:-1].rstrip("/").rstrip() + ' disabled title="Not part of this walk">'
        return re.sub(r"<(?:button|input|select|textarea)\b[^>]*>", add, inner)

    def one(m):
        attrs, inner = m.group(1), m.group(2)
        inner = sample_file(inner)
        action = re.search(r'action="([^"]*)"', attrs).group(1)
        if primary and action.endswith(primary):
            attrs = re.sub(r'\s+enctype="[^"]*"', "", attrs)
            attrs = re.sub(r'method="post"', 'method="get"', attrs)
            attrs = re.sub(r'action="[^"]*"', f'action="{nxt}"', attrs)
            inner = re.sub(r"(<input\b[^>]*type=\"file\"[^>]*?)\s+required", r"\1", inner)
            if primary == "/build":       # the month and the kind of file are fixed for this walk
                inner = re.sub(r'<(input|select)\b[^>]*data-testid="build-(?:month|kind)"[^>]*>', lambda t: disable(t.group(0)), inner)
            if primary == "/approve":      # both boxes start empty: the page asks for a name and the month, and says why when they are wrong
                inner = re.sub(r'(<input\b[^>]*data-testid="approver")', r'\1 placeholder="Your name"', inner)
                inner = re.sub(r'(<input\b[^>]*data-testid="confirm-month")', rf'\1 placeholder="{MONTH}"', inner)
                inner = re.sub(r'(<input\b[^>]*data-testid="(?:approver|confirm-month)"[^>]*?)\s+required', r"\1", inner)
                attrs += f' data-walk-approve="{MONTH}"'
            return f"<form{attrs}>{inner}</form>"
        attrs = re.sub(r'method="post"', 'method="get"', re.sub(r'action="[^"]*"', 'action="#"', attrs))
        return f"<form{attrs}>{disable(inner)}</form>"
    return re.sub(r"<form\b([^>]*)>(.*?)</form>", one, html, flags=re.S)


def sample_file(inner: str) -> str:
    """The walk builds from the sample file, so the file box shows it as chosen and is closed (it would ignore any other file)."""
    inner = re.sub(r'<input\b[^>]*type="file"[^>]*>',
                   f'<input type="text" value="{SAMPLE_FILE}" data-testid="build-file" disabled title="The walk uses this file" readonly>', inner)
    return re.sub(r'(<p[^>]*data-testid="file-name"[^>]*>)No file chosen\.', rf"\1Chosen: {SAMPLE_FILE}", inner)


def bar(step: int, words: str) -> str:
    back = f'<a href="{STEPS[step - 2][1]}" data-testid="walk-back">Back</a>' if step > 1 else '<span class="off" aria-disabled="true">Back</span>'
    if step == 5:       # this step waits for a person: no Next, one link that goes to the approval
        nxt = '<a class="next" href="#approve-h" data-testid="walk-go">Go to the approval</a>'
    else:
        nxt = (f'<a class="next" href="{STEPS[step][1]}" data-testid="walk-next">Next</a>' if step < LAST
               else '<a class="next" href="index.html" data-testid="walk-next">Start again</a>')
    return (f'<aside class="walk" aria-label="Recorded walk" data-testid="walk"><p><span class="count">Step {step} of {LAST}.</span> {words}</p>'
            f'<div class="walk-nav">{back}{nxt}</div></aside>')


def page(step: int, name: str, scenario: str, extra, path: str, primary, words: str) -> str:
    html = render(scenario, extra, path)
    html = forms(html, step, primary, name)
    html = links(html, step)
    if step >= 6:       # the name typed at step 5 is put on these pages by the script; "Pat Owner" is the recorded name until then
        html = re.sub(r'(?<![\w"\'=])Pat Owner', '<span data-walk-name>Pat Owner</span>', html)
    html = html.replace("</header>", "</header>\n" + bar(step, words), 1)
    return html


def side_page(name: str, scenario: str, path: str) -> str:
    html = render(scenario, None, path)
    html = forms(html, 1, None, name)
    html = links(html, 1)
    if name == "about.html":
        html = html.replace("</section>\n</main>", "</section>\n" + NOTE + "\n</main>", 1) if "</section>\n</main>" in html else html.replace("</main>", NOTE + "</main>", 1)
    return html


def build(out: Path) -> list[str]:
    if out.exists():
        shutil.rmtree(out)
    (out / "assets" / "fonts").mkdir(parents=True)
    css = (WEB / "static" / "app.css").read_text(encoding="utf-8").replace('url("/static/fonts/', 'url("fonts/')
    (out / "assets" / "app.css").write_text(css + WALK_CSS, encoding="utf-8", newline="\n")
    (out / "assets" / "walk.js").write_text(WALK_JS, encoding="utf-8", newline="\n")
    for f in (WEB / "static" / "fonts").iterdir():
        shutil.copyfile(f, out / "assets" / "fonts" / f.name)
    files = []
    for step, name, scenario, extra, path, primary, words in STEPS:
        (out / name).write_text(page(step, name, scenario, extra, path, primary, words), encoding="utf-8", newline="\n")
        files.append(name)
    for name, scenario, path in EXTRA:
        (out / name).write_text(side_page(name, scenario, path), encoding="utf-8", newline="\n")
        files.append(name)
    return files


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "try-it"
    files = build(out)
    size = sum(f.stat().st_size for f in out.rglob("*") if f.is_file())
    print(f"{len(files)} pages in {out}, {size / 1024:.0f} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
