"""The threaded browsing journey.

Every page is a Node. A node's parent is the page the user was on when they
navigated to it, so following parents back to the root gives the context the
LLM sees. Typing a URL, searching from the address bar, or going home starts
a new root (a fresh context).

Separately, the back/forward list is a linear history of nodes, exactly like
a normal browser: navigating from the middle of it drops the forward entries.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field

_ids = itertools.count(1)

# kind values
HOME = "home"  # the static Google homepage, never generated
SEARCH = "search"  # a Google results page
LUCKY = "lucky"  # "I'm Feeling Delusional": straight to an invented site
TYPED = "typed"  # URL typed into the address bar
LINK = "link"  # link clicked
FORM = "form"  # form submitted
OTHER = "other"  # any other navigation (e.g. page script set location)


@dataclass(eq=False)
class Node:
    url: str
    kind: str
    description: str
    parent: Node | None = None
    html: str | None = None
    title: str = ""
    failed: bool = False
    id: int = field(default_factory=lambda: next(_ids))

    def path(self) -> list[Node]:
        """Nodes from the root of this journey down to (and including) self."""
        nodes = []
        node: Node | None = self
        while node is not None:
            nodes.append(node)
            node = node.parent
        return nodes[::-1]


class Journey:
    def __init__(self) -> None:
        self.history: list[Node] = []
        self.index = -1

    @property
    def current(self) -> Node | None:
        return self.history[self.index] if self.index >= 0 else None

    def push(self, node: Node) -> None:
        del self.history[self.index + 1 :]
        self.history.append(node)
        self.index = len(self.history) - 1

    def discard_current(self) -> None:
        """Remove the current entry (used when its generation is abandoned).

        A pending entry is always the newest one, since push() drops the
        forward list, so the previous entry becomes current.
        """
        if self.index < 0:
            return
        del self.history[self.index]
        self.index -= 1

    def can_back(self) -> bool:
        return self.index > 0

    def can_forward(self) -> bool:
        return self.index < len(self.history) - 1

    def back(self) -> Node | None:
        if self.can_back():
            self.index -= 1
        return self.current

    def forward(self) -> Node | None:
        if self.can_forward():
            self.index += 1
        return self.current
