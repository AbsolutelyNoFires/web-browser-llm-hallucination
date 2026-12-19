"""Turning address-bar input and page navigations into journey nodes."""

from __future__ import annotations

import re
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit

from . import journey
from .journey import Node

HOME_URL = "https://www.google.com/"
_GOOGLE_HOSTS = {"google.com", "www.google.com"}
_DOMAIN_LIKE = re.compile(r"^[\w-]+(\.[\w-]+)+(:\d+)?([/?#].*)?$")


def search_url(query: str) -> str:
    return "https://www.google.com/search?" + urlencode({"q": query})


def interpret_address(text: str) -> tuple[str, str] | None:
    """Address-bar text -> ("url", url) or ("search", query), or None if blank."""
    text = text.strip()
    if not text:
        return None
    if re.match(r"^https?://", text, re.I):
        return "url", text
    if " " not in text and _DOMAIN_LIKE.match(text):
        return "url", "https://" + text
    return "search", text


def _quote(text: str, limit: int = 120) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit] + "…"


def _on(parent: Node | None) -> str:
    if parent is None:
        return ""
    return f'On "{_quote(parent.title)}", ' if parent.title else f"On {parent.url}, "


def home_node() -> Node:
    from .pages import HOME_HTML

    return Node(HOME_URL, journey.HOME, "Opened the browser home page (Google).", html=HOME_HTML, title="Google")


def _search_or_home(url: str, parent: Node | None, fresh: bool) -> Node | None:
    """Nodes for google.com URLs: the static homepage, a results page, or a lucky jump."""
    parts = urlsplit(url)
    if parts.netloc.lower() not in _GOOGLE_HOSTS:
        return None
    if parts.path in ("", "/"):
        return home_node()
    if parts.path != "/search":
        return None
    params = parse_qs(parts.query)
    query = (params.get("q") or [""])[0].strip()
    if not query:
        return home_node()
    parent = None if fresh or (parent and parent.kind == journey.HOME) else parent
    if "btnI" in params:
        slug = re.sub(r"[^a-z0-9]+", "", query.lower())[:40] or "delusional"
        site = f"https://www.{slug}.com/"
        desc = f'Searched Google for "{_quote(query)}" and pressed "I\'m Feeling Delusional", landing directly on {site}'
        return Node(site, journey.LUCKY, desc, parent=parent)
    again = " again" if parent is not None and parent.kind == journey.SEARCH else ""
    clean = search_url(query)
    return Node(clean, journey.SEARCH, f'Searched Google{again} for "{_quote(query)}".', parent=parent)


def from_address(text: str) -> Node | None:
    """A fresh-context node for something typed into the address bar."""
    interpreted = interpret_address(text)
    if interpreted is None:
        return None
    what, value = interpreted
    if what == "search":
        return _search_or_home(search_url(value), None, fresh=True)
    node = _search_or_home(value, None, fresh=True)
    if node is not None:
        return node
    return Node(value, journey.TYPED, f"Typed {value} into the address bar (no prior context).")


def _strip_params(url: str, names: set[str]) -> str:
    if not names:
        return url
    parts = urlsplit(url)
    kept = [(k, v) for k, vs in parse_qs(parts.query, keep_blank_values=True).items() if k not in names for v in vs]
    return urlunsplit(parts._replace(query=urlencode(kept)))


def from_page(url: str, info: dict | None, parent: Node | None) -> Node:
    """A node for a navigation started from inside a page.

    `info` is what the injected script recorded about the click or submit:
    {"kind": "link", "text", "href"} or
    {"kind": "form", "method", "action", "submitter", "fields": [[name, value, type], ...]}.
    """
    info = info or {}
    if info.get("kind") == "form":
        secret = {name for name, _value, kind in info.get("fields", []) if kind == "password"}
        url = _strip_params(url, secret)

    node = _search_or_home(url, parent, fresh=False)
    if node is not None:
        return node

    if info.get("kind") == "form":
        fields = ", ".join(
            f'{name}="{"••••••" if kind == "password" else _quote(value, 200)}"'
            for name, value, kind in info.get("fields", [])
        )
        button = f' using the "{_quote(info["submitter"])}" button' if info.get("submitter") else ""
        method = (info.get("method") or "get").upper()
        desc = f"{_on(parent)}submitted a form{button} ({method} {url})"
        desc += f" with: {fields}." if fields else " with no fields filled in."
        return Node(url, journey.FORM, desc[0].upper() + desc[1:], parent=parent)

    if info.get("kind") == "link" and info.get("text"):
        desc = f'{_on(parent)}clicked the link "{_quote(info["text"])}" ({url}).'
        return Node(url, journey.LINK, desc[0].upper() + desc[1:], parent=parent)

    desc = f"{_on(parent)}followed a link to {url}."
    return Node(url, journey.OTHER, desc[0].upper() + desc[1:], parent=parent)
