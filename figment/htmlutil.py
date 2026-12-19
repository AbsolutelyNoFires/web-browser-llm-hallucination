"""Helpers for cleaning up model output and summarising generated pages."""

from __future__ import annotations

import re
from html import unescape
from html.parser import HTMLParser

_THINK = re.compile(r"<(think|thinking|reasoning)>.*?</\1>", re.S | re.I)
_FENCE = re.compile(r"```(?:html|HTML)?\s*\n(.*?)(?:\n```|$)", re.S)
_DOC_START = re.compile(r"<!doctype html|<html[\s>]", re.I)
_DOC_END = re.compile(r"</html\s*>", re.I)
_LOOKS_LIKE_MARKUP = re.compile(r"<(body|div|main|header|section|h1|p)[\s>]", re.I)
_TITLE = re.compile(r"<title[^>]*>(.*?)</title\s*>", re.S | re.I)
_STYLE = re.compile(r"<style[^>]*>.*?</style\s*>", re.S | re.I)


def extract_html(text: str) -> str | None:
    """Pull an HTML document out of a model response, or None if there isn't one.

    Handles reasoning blocks, markdown fences, chatter before or after the
    document, and truncated output (browsers render unclosed HTML fine).
    """
    text = _THINK.sub("", text or "")
    # A reasoning block that never closed means the answer was cut off.
    if text.lstrip().lower().startswith("<think>"):
        return None

    fenced = _FENCE.search(text)
    if fenced and _DOC_START.search(fenced.group(1)):
        text = fenced.group(1)

    start = _DOC_START.search(text)
    if start:
        end = None
        for end in _DOC_END.finditer(text, start.start()):
            pass
        return text[start.start() : end.end() if end else len(text)].strip()

    if _LOOKS_LIKE_MARKUP.search(text):
        return f"<!DOCTYPE html>\n<html><head><meta charset='utf-8'></head><body>\n{text.strip()}\n</body></html>"
    return None


def title_of(html: str) -> str:
    match = _TITLE.search(html or "")
    return " ".join(unescape(match.group(1)).split()) if match else ""


def stylesheet_of(html: str, limit: int = 6000) -> str:
    """The page's <style> blocks, for keeping a site's look consistent."""
    styles = "\n".join(_STYLE.findall(html or ""))
    return styles[:limit]


class _TextExtractor(HTMLParser):
    _SKIP = {"script", "style", "svg", "noscript", "template"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skipping = 0

    def handle_starttag(self, tag, attrs):
        if tag in self._SKIP:
            self._skipping += 1

    def handle_endtag(self, tag):
        if tag in self._SKIP and self._skipping:
            self._skipping -= 1

    def handle_data(self, data):
        if not self._skipping:
            self.parts.append(data)


def text_excerpt(html: str, limit: int = 1500) -> str:
    """Readable text of a page, whitespace-collapsed and truncated."""
    parser = _TextExtractor()
    parser.feed(html or "")
    text = " ".join(" ".join(parser.parts).split())
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + " …"
