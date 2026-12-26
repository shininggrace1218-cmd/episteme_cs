"""안전한 Markdown 렌더링. 원본 HTML은 실행하지 않고, 결과도 허용 목록으로 한 번 더 거른다."""
from __future__ import annotations

import html
import re

import nh3
from markdown_it import MarkdownIt

from .notes import LINK_RE, outside_code

_md = MarkdownIt("commonmark", {"html": False, "linkify": False, "typographer": False}).enable(["table", "strikethrough"])
TAGS = {"a", "p", "br", "hr", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "strong", "em", "s", "code", "pre", "blockquote", "table", "thead", "tbody", "tr", "th", "td", "details", "summary", "span", "div", "img"}
ATTRS = {"a": {"href", "title", "class"}, "img": {"src", "alt", "title"}, "code": {"class"}, "th": {"style"}, "td": {"style"}, "span": {"class"}, "div": {"class"}, "details": {"class", "open"}, "ol": {"start"}}
CALLOUT = re.compile(r"<blockquote>\s*<p>\[!(\w+)\]([+-]?)[ \t]*([^\n<]*)(?:\n|</p>)?(.*?)</blockquote>", re.S)


def render(text: str, link=None, open_answers: bool = False, shift: int = 0) -> str:
    """link(이름) -> URL 또는 None. None이면 링크 없이 글자만 남긴다."""
    def sub(m):
        target, shown = m.group(1).strip(), (m.group(3) or m.group(1)).strip()
        url = link(target) if link else None
        safe = re.sub(r"([\[\]\\])", r"\\\1", shown)
        return f"[{safe}](<{url}>)" if url else safe

    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    out = _md.render(outside_code(text, lambda t: LINK_RE.sub(sub, t)))

    def callout(m):
        kind, fold, title, rest = m.group(1).lower(), m.group(2), m.group(3).strip(), m.group(4).strip()
        if rest and not rest.startswith("<"):
            rest = "<p>" + rest
        if fold:
            return f'<details class="callout {html.escape(kind)}"{" open" if open_answers or fold == "+" else ""}><summary>{title or kind}</summary>{rest}</details>'
        return f'<div class="callout {html.escape(kind)}"><p><strong>{title or kind}</strong></p>{rest}</div>'

    out = CALLOUT.sub(callout, out)
    if shift:
        out = re.sub(r"<(/?)h([1-6])>", lambda m: f"<{m.group(1)}h{min(6, int(m.group(2)) + shift)}>", out)
    out = out.replace("<table>", '<div class="table-wrap"><table>').replace("</table>", "</table></div>")
    return nh3.clean(out, tags=TAGS, attributes=ATTRS, url_schemes={"http", "https", "mailto"}, link_rel="noopener noreferrer")


def plain(text: str) -> str:
    """검색 색인과 요약용 평문"""
    t = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    t = LINK_RE.sub(lambda m: m.group(3) or m.group(1), t)
    t = re.sub(r"```.*?```", " ", t, flags=re.S)
    t = re.sub(r"\[!\w+\][+-]?", "", t)
    t = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"[*_`>#|~]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()
