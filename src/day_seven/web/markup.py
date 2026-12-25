"""Turn the agent's own marks into safe markup.

Everything is escaped first. Only five things are then made from the escaped text: bold (**x**), bullet and number
lists, and links that start with http:// or https://. No raw HTML from the agent ever reaches the page.
"""
from __future__ import annotations

import html
import re

from markupsafe import Markup
from pckit import redact

VISIBLE_LINES = 8
INLINE = re.compile(r"\*\*(.+?)\*\*|\[([^\]\n]+?)\]\((https?://[^\s)]+)\)|(https?://[^\s<>]+)")
TRAILING = re.compile(r"(?:[.,;:!?)]|&quot;|&#x27;|&gt;)+$")
BULLET = re.compile(r"^\s*(?:[-*\u2022])\s+(.*)$")
NUMBER = re.compile(r"^\s*\d+[.)]\s+(.*)$")
HEADING = re.compile(r"^\s*#{1,6}\s+(.*)$")


def _link(url: str, label: str | None = None) -> str:
    return f'<a href="{url}" rel="noopener noreferrer" target="_blank">{label if label is not None else url}</a>'


def _inline(escaped: str) -> str:
    def sub(m: re.Match) -> str:
        if m.group(1) is not None:
            return f"<strong>{m.group(1)}</strong>"
        if m.group(3) is not None:
            return _link(m.group(3), m.group(2))
        url = m.group(4)
        tail = TRAILING.search(url)
        end = tail.group(0) if tail else ""
        url = url[:len(url) - len(end)]
        return _link(url) + end if url else m.group(0)
    return INLINE.sub(sub, escaped)


def _blocks(text: str) -> list[tuple[str, str, int]]:
    """(html, kind, lines) for each block."""
    out: list[tuple[str, str, int]] = []
    para: list[str] = []
    items: list[str] = []
    kind = ""

    def flush_para():
        if para:
            out.append((f"<p>{'<br>'.join(_inline(html.escape(l.strip(), quote=True)) for l in para)}</p>", "p", len(para)))
            para.clear()

    def flush_list():
        nonlocal kind
        if items:
            tag = "ol" if kind == "n" else "ul"
            out.append((f"<{tag}>" + "".join(f"<li>{_inline(html.escape(i, quote=True))}</li>" for i in items) + f"</{tag}>", tag, len(items)))
            items.clear()
        kind = ""

    for line in text.replace("\r\n", "\n").split("\n"):
        if not line.strip():
            flush_para(); flush_list()
            continue
        b, n, h = BULLET.match(line), NUMBER.match(line), HEADING.match(line)
        if b or n:
            flush_para()
            want = "b" if b else "n"
            if kind and kind != want:
                flush_list()
            kind = want
            items.append((b or n).group(1).strip())
        elif h:
            flush_para(); flush_list()
            out.append((f"<p><strong>{_inline(html.escape(h.group(1).strip(), quote=True))}</strong></p>", "p", 1))
        else:
            flush_list()
            para.append(line)
    flush_para(); flush_list()
    return out


def render(text: str, visible_lines: int = VISIBLE_LINES) -> Markup:
    blocks = _blocks(redact.mask_text(text or ""))  # mask before anything is shown
    if not blocks:
        return Markup("")
    shown, count = 0, 0
    for _, _, lines in blocks:
        if count >= visible_lines:
            break
        shown += 1
        count += lines
    head = "".join(b[0] for b in blocks[:shown])
    rest = blocks[shown:]
    if not rest:
        return Markup(head)
    more = sum(b[2] for b in rest)
    return Markup(f'{head}<details class="more"><summary>Show all ({more} more line{"s" if more != 1 else ""})</summary>'
                  f'{"".join(b[0] for b in rest)}</details>')
