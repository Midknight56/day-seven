import re

from day_seven.web import markup


def html(text, **kw):
    return str(markup.render(text, **kw))


def test_script_tag_is_escaped_and_never_reaches_the_page():
    out = html("Hello <script>alert(1)</script> world")
    assert "<script" not in out and "&lt;script&gt;alert(1)&lt;/script&gt;" in out


def test_other_raw_html_is_escaped():
    for bad in ('<img src=x onerror=alert(1)>', '<a href="javascript:alert(1)">x</a>', '<iframe src="//evil"></iframe>',
                '<style>body{display:none}</style>', "<b onmouseover=alert(1)>x</b>"):
        out = html(bad)
        assert not re.search(r"<(img|a|iframe|style|b)\b", out), out
        assert "&lt;" in out


def test_only_our_own_tags_come_out():
    out = html("**bold** and a list\n\n- one\n- two\n\n1. first\n2. second\n\nsee https://example.com/a?b=1&c=2.")
    tags = set(re.findall(r"</?([a-z0-9]+)", out))
    assert tags <= {"p", "strong", "ul", "ol", "li", "a", "br", "details", "summary", "div"}


def test_bold_lists_and_links_become_real_markup():
    out = html("**What I found**\n- **Listings:** 0 found\n- second\n\n1. one\n2. two\n\nSee https://example.com/x.")
    assert "<strong>What I found</strong>" in out
    assert out.count("<li>") == 4 and "<ul>" in out and "<ol>" in out
    assert '<a href="https://example.com/x" rel="noopener noreferrer" target="_blank">https://example.com/x</a>.' in out


def test_markdown_link_form():
    out = html("Open [the console](https://example.com/console) now")
    assert '<a href="https://example.com/console"' in out and ">the console</a>" in out


def test_javascript_and_data_links_are_text_not_links():
    for bad in ("[x](javascript:alert(1))", "javascript:alert(1)", "[x](data:text/html;base64,AAAA)", "[x](//evil.example)"):
        assert "<a " not in html(bad), bad


def test_quotes_cannot_break_out_of_the_link():
    out = html('https://example.com/"onmouseover="alert(1)')
    assert 'onmouseover="' not in out and '" onmouseover' not in out
    assert "&quot;" in out


def test_ampersand_in_a_link_is_escaped_once():
    out = html("https://example.com/?a=1&b=2")
    assert 'href="https://example.com/?a=1&amp;b=2"' in out


def test_long_answers_show_the_first_lines_and_a_show_all_control():
    text = "\n".join(f"line {i}" for i in range(30)).replace("\n", "\n\n")
    out = html(text)
    assert "<details" in out and "Show all" in out
    visible = out.split("<details")[0]
    assert "line 0" in visible and "line 29" not in visible
    assert "line 29" in out
    assert "Show all (22 more lines)" in out                       # the plural for many
    one = html("\n\n".join(f"line {i}" for i in range(9)))        # nine lines, eight shown: one is folded
    assert "Show all (1 more line)" in one and "1 more lines" not in one


def test_short_answers_have_no_show_all():
    assert "Show all" not in html("Short answer.\n\n- a\n- b")


def test_empty_text_is_empty():
    assert html("") == ""
