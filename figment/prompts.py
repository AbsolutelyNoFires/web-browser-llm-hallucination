"""Building the chat messages that ask the model to invent a page."""

from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

from . import journey
from .htmlutil import stylesheet_of, text_excerpt
from .journey import Node

MAX_STEPS = 12

SYSTEM_PROMPT = """\
You are the rendering engine of a toy web browser in which every web page is \
invented on the fly. Given a URL and how the user got there, write the complete \
HTML for that page as it plausibly exists.

Rules:
- Reply with exactly one HTML document starting with <!DOCTYPE html>. No markdown \
fences, no explanations before or after.
- Include a <title>. Put all CSS in <style> in the <head>. Never load external \
stylesheets, fonts, scripts or images: draw visuals with emoji, inline SVG and CSS.
- Make it feel like a real site: navigation, a footer, and specific, concrete \
content (names, prices, dates, quotes) rather than placeholders or lorem ipsum.
- Give it plenty of links. Internal links use site-relative paths with meaningful \
slugs (e.g. /recipes/pumpkin-bread); links to other sites use full https:// URLs. \
Never use href="#" or javascript: links.
- Forms (search boxes, logins, checkouts, comments) need an action path, a method \
and named inputs, so they can be submitted.
- Stay consistent with the journey: the page must deliver what the link or form \
that led here promised, and respond to anything the user submitted.
- Keep the document compact; it must finish within your output limit.\
"""

SEARCH_INSTRUCTIONS = """\
This is a Google search results page for the query "{query}". Make it look like \
Google's results page: the Google logo linking to /, a search form (action \
"/search", method get, input name "q") prefilled with the query, and 8-10 \
results. Each result has a title linking to a page on a plausible, invented \
website relevant to the query and the journey, the site's URL, and a snippet. \
Mix in the odd "People also ask" or related searches block if it fits.\
"""


def _host(url: str) -> str:
    host = urlsplit(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host


def _same_site_stylesheet(node: Node) -> str:
    """CSS from the nearest earlier page on the same site in this journey."""
    host = _host(node.url)
    ancestor = node.parent
    while ancestor is not None:
        if ancestor.html and not ancestor.failed and _host(ancestor.url) == host:
            return stylesheet_of(ancestor.html)
        ancestor = ancestor.parent
    return ""


def build_messages(node: Node) -> list[dict]:
    steps = [n for n in node.path() if n.kind != journey.HOME]
    lines = [f"URL: {node.url}", "", "How the user got here:"]
    omitted = max(0, len(steps) - MAX_STEPS)
    if omitted:
        lines.append(f"(… {omitted} earlier steps omitted …)")
        steps = steps[omitted:]
    lines += [f"{i}. {n.description}" for i, n in enumerate(steps, start=omitted + 1)]

    parent = node.parent
    if parent is not None and parent.html and not parent.failed:
        label = f'"{parent.title}"' if parent.title else parent.url
        lines += ["", f"The page the user just left ({label}) said:", text_excerpt(parent.html)]

    if urlsplit(node.url).path == "/search" and _host(node.url) == "google.com":
        query = (parse_qs(urlsplit(node.url).query).get("q") or [""])[0]
        lines += ["", SEARCH_INSTRUCTIONS.format(query=query)]
    else:
        css = _same_site_stylesheet(node)
        if css:
            lines += ["", "This site's existing stylesheet. Reuse it so the site looks consistent:", css]
        elif node.kind == journey.TYPED:
            lines += ["", "Invent what this site is from its domain name and path alone."]

    lines += ["", f"Write the HTML for {node.url} now."]
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "\n".join(lines)},
    ]
