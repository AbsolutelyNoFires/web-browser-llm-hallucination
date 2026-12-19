"""The browser window: toolbar, address bar, page view and status bar."""

from __future__ import annotations

import threading
import time

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QToolBar,
    QToolButton,
    QWidget,
)

from . import navigation, prompts
from .htmlutil import extract_html, text_excerpt, title_of
from .journey import Journey, Node
from .llm import Aborted, ChatClient, EndpointConfig, LLMError
from .pages import error_page
from .settings import SettingsDialog, load_config, save_config
from .webview import BrowserView

APP_NAME = "Figment"

STYLE = """
QMainWindow { background: #fff8ec; }
QToolBar { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #ffe9c7, stop:1 #ffd9a0);
           border: none; border-bottom: 3px solid #3b2f4a; padding: 6px 8px; spacing: 6px; }
QToolButton { background: #fffdf7; border: 2px solid #3b2f4a; border-radius: 15px;
              min-width: 30px; min-height: 30px; max-width: 30px; max-height: 30px;
              font-size: 16px; font-weight: bold; color: #3b2f4a; }
QToolButton:hover { background: #fff3b0; }
QToolButton:pressed { background: #ffd36e; padding-top: 2px; }
QToolButton:disabled { color: #c9bca8; border-color: #c9bca8; background: #fbf3e6; }
#addressFrame { background: #fffdf7; border: 2px solid #3b2f4a; border-radius: 17px; }
#addressFrame QLineEdit { border: none; background: transparent; font-size: 14px; padding: 5px 4px; color: #2a2233; }
#orb { font-size: 16px; padding-left: 8px; }
QStatusBar { background: #fff3dc; border-top: 2px solid #3b2f4a; color: #5a4a6a; }
QStatusBar QLabel { padding: 0 6px; }
"""


class Generator(QObject):
    """Runs page generations on a worker thread, strictly one at a time.

    Starting a new generation aborts the running one (closing its socket, so a
    local server stops working on it) and waits for it to unwind before the
    next request goes out.
    """

    finished = Signal(int, str, str)  # request id, model output, error message

    def __init__(self) -> None:
        super().__init__()
        self._http_lock = threading.Lock()
        self._client: ChatClient | None = None

    def start(self, request_id: int, cfg: EndpointConfig, messages: list[dict]) -> None:
        self.abort()
        client = ChatClient()
        self._client = client

        def run() -> None:
            with self._http_lock:
                try:
                    text = client.complete(cfg, messages)
                except Aborted:
                    return
                except LLMError as exc:
                    self.finished.emit(request_id, "", str(exc))
                    return
                except Exception as exc:  # never let a worker die silently
                    self.finished.emit(request_id, "", f"{type(exc).__name__}: {exc}")
                    return
            self.finished.emit(request_id, text, "")

        threading.Thread(target=run, name=f"generate-{request_id}", daemon=True).start()

    def abort(self) -> None:
        if self._client is not None:
            self._client.abort()
            self._client = None


def _button(text: str, tip: str, slot) -> QToolButton:
    button = QToolButton()
    button.setText(text)
    button.setToolTip(tip)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.clicked.connect(slot)
    return button


class BrowserWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setStyleSheet(STYLE)
        self.resize(1200, 820)
        self.cfg = load_config()
        self.journey = Journey()
        self.generator = Generator()
        self.generator.finished.connect(self._generated)
        self._request_id = 0
        self._loading: Node | None = None
        self._loading_is_new = False
        self._started = 0.0

        self.view = BrowserView(self)
        self.view.browser_page.navigation_requested.connect(self._page_navigation)
        self.view.titleChanged.connect(lambda _t: self._update_title())
        self.setCentralWidget(self.view)

        self._build_toolbar()
        self._build_statusbar()
        self._build_shortcuts()

        self._tick = QTimer(self)
        self._tick.setInterval(250)
        self._tick.timeout.connect(self._update_status)

        self.go_home()

    # ---------------------------------------------------------------- layout

    def _build_toolbar(self) -> None:
        bar = QToolBar("Navigation")
        bar.setMovable(False)
        bar.setFloatable(False)
        bar.toggleViewAction().setVisible(False)
        self.addToolBar(bar)

        self.back_button = _button("◀", "Back (Alt+Left)", self.go_back)
        self.forward_button = _button("▶", "Forward (Alt+Right)", self.go_forward)
        self.reload_button = _button("⟳", "Reload: imagine this page again (F5)", self.reload_or_stop)
        self.home_button = _button("⌂", "Home", self.go_home)
        for button in (self.back_button, self.forward_button, self.reload_button, self.home_button):
            bar.addWidget(button)

        frame = QFrame()
        frame.setObjectName("addressFrame")
        row = QHBoxLayout(frame)
        row.setContentsMargins(2, 0, 8, 0)
        row.setSpacing(2)
        orb = QLabel("🔮")
        orb.setObjectName("orb")
        orb.setToolTip("Connection: imaginary\nEverything on this page was made up just now.")
        self.address = QLineEdit()
        self.address.setPlaceholderText("Search Google or type a URL")
        self.address.returnPressed.connect(self._address_entered)
        row.addWidget(orb)
        row.addWidget(self.address, 1)
        bar.addWidget(frame)

        bar.addWidget(_button("⚙", "Settings", self.open_settings))

    def _build_statusbar(self) -> None:
        self.status_label = QLabel()
        self.model_label = QLabel()
        status = self.statusBar()
        status.addWidget(self.status_label, 1)
        status.addPermanentWidget(self.model_label)
        self._update_model_label()

    def _build_shortcuts(self) -> None:
        shortcuts = [
            ([QKeySequence(QKeySequence.StandardKey.Back), "Alt+Left"], self.go_back),
            ([QKeySequence(QKeySequence.StandardKey.Forward), "Alt+Right"], self.go_forward),
            (["F5", "Ctrl+R"], self.reload),
            (["Escape"], self.stop),
            (["Ctrl+L", "F6", "Alt+D"], self._focus_address),
            (["Alt+Home"], self.go_home),
        ]
        for keys, slot in shortcuts:
            action = QAction(self)
            action.setShortcuts([QKeySequence(k) if isinstance(k, str) else k for k in keys])
            action.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
            action.triggered.connect(slot)
            self.addAction(action)

    # ------------------------------------------------------------ navigation

    def go_home(self) -> None:
        self._navigate(navigation.home_node())

    def go_back(self) -> None:
        self._abandon_loading()
        if self.journey.can_back():
            self._show(self.journey.back())

    def go_forward(self) -> None:
        self._abandon_loading()
        if self.journey.can_forward():
            self._show(self.journey.forward())

    def reload(self) -> None:
        node = self.journey.current
        if node is None or self._loading is not None:
            return
        if node.html is not None and not node.failed and node.kind == "home":
            self._show(node)
            return
        self._generate(node, is_new=False)

    def stop(self) -> None:
        if self._loading is not None:
            self._abandon_loading()
            self._show(self.journey.current)
            self.status_label.setText("Stopped. The page will never know what it could have been.")

    def reload_or_stop(self) -> None:
        self.stop() if self._loading is not None else self.reload()

    def _address_entered(self) -> None:
        node = navigation.from_address(self.address.text())
        if node is not None:
            self._navigate(node)
            self.view.setFocus()

    def _page_navigation(self, url: str, info) -> None:
        self._abandon_loading()
        self._navigate(navigation.from_page(url, info, self.journey.current))

    def _navigate(self, node: Node) -> None:
        self._abandon_loading()
        self.journey.push(node)
        if node.html is not None:
            self._show(node)
        else:
            self._generate(node, is_new=True)

    def _abandon_loading(self) -> None:
        """Cancel an in-flight generation, dropping its history entry if it was new."""
        if self._loading is None:
            return
        self.generator.abort()
        self._request_id += 1
        if self._loading_is_new and self.journey.current is self._loading:
            self.journey.discard_current()
        self._loading = None
        self._set_loading(False)

    # ------------------------------------------------------------ generation

    def _generate(self, node: Node, is_new: bool) -> None:
        self._request_id += 1
        self._loading = node
        self._loading_is_new = is_new
        self._started = time.monotonic()
        self.address.setText(node.url)
        self._set_loading(True)
        self.generator.start(self._request_id, self.cfg, prompts.build_messages(node))

    def _generated(self, request_id: int, text: str, error: str) -> None:
        if request_id != self._request_id or self._loading is None:
            return  # a generation we already gave up on
        node = self._loading
        self._loading = None
        self._set_loading(False)
        seconds = time.monotonic() - self._started

        html = None if error else extract_html(text)
        if error:
            node.html = error_page("This site can't be imagined", error, "Check the endpoint in ⚙ Settings.")
            node.failed = True
            self.status_label.setText("The imagination failed.")
        elif html is None:
            node.html = error_page(
                "That wasn't a web page",
                text_excerpt(text, 600) or "(the model replied with nothing at all)",
                "The model answered, but not with HTML. Try reloading, or a different model.",
            )
            node.failed = True
            self.status_label.setText("The model rambled instead of building a page.")
        else:
            node.html = html
            node.title = title_of(html)
            node.failed = False
            self.status_label.setText(f"Imagined in {seconds:.1f} s.")
        if node is self.journey.current:
            self._show(node, keep_status=True)

    # --------------------------------------------------------------- display

    def _show(self, node: Node | None, keep_status: bool = False) -> None:
        if node is None:
            return
        self.view.show_html(node.html or "", node.url)
        self.address.setText("" if node.kind == "home" else node.url)
        self.address.setCursorPosition(0)
        if not keep_status:
            self.status_label.setText("")
        self._update_buttons()
        self._update_title()

    def _set_loading(self, loading: bool) -> None:
        self.reload_button.setText("✕" if loading else "⟳")
        self.reload_button.setToolTip("Stop (Esc)" if loading else "Reload: imagine this page again (F5)")
        if loading:
            self._tick.start()
            self._update_status()
        else:
            self._tick.stop()
        self._update_buttons()

    def _update_status(self) -> None:
        if self._loading is None:
            return
        dots = "." * (int(time.monotonic() * 2) % 4)
        seconds = time.monotonic() - self._started
        self.status_label.setText(f"🔮 Hallucinating {self._loading.url}{dots:<3}  {seconds:.0f} s")

    def _update_buttons(self) -> None:
        self.back_button.setEnabled(self.journey.can_back())
        self.forward_button.setEnabled(self.journey.can_forward())

    def _update_title(self) -> None:
        node = self.journey.current
        title = node.title if node and node.title else self.view.title()
        if not title or title.startswith("data:"):
            self.setWindowTitle(APP_NAME)
        else:
            self.setWindowTitle(f"{title} — {APP_NAME}")

    def _update_model_label(self) -> None:
        self.model_label.setText(f"🧠 {self.cfg.model or 'default model'} @ {self.cfg.base_url}")

    def _focus_address(self) -> None:
        self.address.setFocus()
        self.address.selectAll()

    # -------------------------------------------------------------- settings

    def open_settings(self) -> None:
        dialog = SettingsDialog(self.cfg, self)
        if dialog.exec():
            self.cfg = dialog.config()
            save_config(self.cfg)
            self._update_model_label()

    def closeEvent(self, event) -> None:
        self.generator.abort()
        super().closeEvent(event)
