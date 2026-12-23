"""One theme: every colour, radius, shadow and font is a named value at the top of app.css.

Fonts are files in the repo with their licence beside them. No page asks any other host for anything.
"""
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "src" / "day_seven" / "web"
CSS = WEB / "static" / "app.css"
FONTS = WEB / "static" / "fonts"
ROOT = Path(__file__).resolve().parents[2]
NAMED = r"\b(white|black|red|green|blue|gray|grey|navy|maroon|orange|yellow|silver|teal|olive|purple|brown|gold|ivory|beige|tan)\b"


def css_text() -> str:
    return re.sub(r"/\*.*?\*/", "", CSS.read_text(encoding="utf-8"), flags=re.S)


def outside_root(css: str) -> str:
    return re.sub(r":root\s*\{[^}]*\}", "", css, count=1, flags=re.S)


def declarations(css: str):
    body = re.sub(r"@font-face\s*\{[^}]*\}", "", css, flags=re.S)
    return re.findall(r"([\w-]+)\s*:\s*([^;{}]+)", body)


def test_theme_block_exists_and_names_the_look():
    css = css_text()
    root = re.search(r":root\s*\{([^}]*)\}", css, flags=re.S)
    assert root, "app.css has no :root theme block"
    names = set(re.findall(r"(--[\w-]+)\s*:", root.group(1)))
    for needed in ("--paper", "--card", "--ink", "--seal", "--font-serif", "--font-sans", "--radius", "--shadow-card"):
        assert needed in names, f"{needed} is not a named value in the theme block"


def colour_offenders(css: str) -> list[str]:
    bad = []
    for prop, value in declarations(outside_root(css)):
        if re.search(r"#[0-9a-fA-F]{3,8}\b|\brgba?\(|\bhsla?\(", value) or re.search(NAMED, value, flags=re.I):
            bad.append(f"{prop}: {value.strip()}")
    return bad


def test_no_colour_is_written_outside_the_theme_block():
    assert colour_offenders(css_text()) == []


def test_the_colour_check_can_fail():
    css = ":root { --ink: #123456; } a { color: #fff; } b { border: 1px solid red; } i { background: rgba(0,0,0,.5); } p { color: var(--ink); }"
    assert len(colour_offenders(css)) == 3


def test_radius_shadow_and_font_are_named_values():
    rest = outside_root(css_text())
    bad = []
    for prop, value in declarations(rest):
        if prop in ("border-radius", "box-shadow", "font-family", "text-shadow"):
            if not re.fullmatch(r"\s*(var\(--[\w-]+\)|0|none|inherit)\s*", value):
                bad.append(f"{prop}: {value.strip()}")
    assert bad == []


def test_no_colour_or_style_attribute_in_a_template():
    bad = []
    for path in (WEB / "templates").glob("*.html"):
        text = path.read_text(encoding="utf-8")
        if re.search(r"\sstyle\s*=", text):
            bad.append(f"{path.name}: style attribute")
        if re.search(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b(?![\w-])", re.sub(r"href=\"#[\w-]+\"", "", text)):
            bad.append(f"{path.name}: colour")
    assert bad == []


def test_fonts_are_files_in_the_repo_with_their_licence():
    css = css_text()
    urls = re.findall(r"@font-face\s*\{[^}]*?url\(\s*['\"]?([^)'\"]+)", css, flags=re.S)
    assert len(urls) >= 2, "the serif and the sans face must both be declared"
    for url in urls:
        assert url.startswith("/static/fonts/"), url
        assert (WEB / "static" / "fonts" / Path(url).name).stat().st_size > 10_000, url
    licences = [p.name for p in FONTS.glob("OFL*.txt")]
    assert len(licences) >= 2
    for p in FONTS.glob("OFL*.txt"):
        assert "SIL Open Font License" in p.read_text(encoding="utf-8")


def test_nothing_is_fetched_from_another_host():
    assert not re.search(r"https?://|//fonts\.", css_text())
    for path in (WEB / "templates").glob("*.html"):
        text = path.read_text(encoding="utf-8")
        for tag in re.findall(r"<(?:link|script|img)\b[^>]*>", text):
            assert not re.search(r"(?:href|src)\s*=\s*[\"'](?:https?:)?//", tag), f"{path.name}: {tag}"


def test_fonts_ship_with_the_package_and_are_recorded():
    assert "web/static/fonts/*" in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    decisions = (ROOT / "docs" / "DECISIONS.md").read_text(encoding="utf-8")
    assert "Source Serif 4" in decisions and "Source Sans 3" in decisions and "SIL Open Font License" in decisions
