"""The embedded page view: shows generated HTML and reports navigations.

Nothing here touches the network. Pages are loaded with setHtml(), every
outgoing request is blocked, and every navigation is rejected and handed to
the browser window to be generated instead.
"""

from __future__ import annotations

import json

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtWebEngineCore import (
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineScript,
    QWebEngineSettings,
    QWebEngineUrlRequestInterceptor,
)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QMenu

WORLD = QWebEngineScript.ScriptWorldId.ApplicationWorld

# Runs in an isolated JS world before each page's own scripts. Records what
# the user clicked or submitted, so the journey can say "clicked 'About us'",
# and turns dead links (href="#", javascript:) into real navigations.
INJECTED_JS = r"""
(function () {
  window.__figment = null;
  function slug(text) {
    return (text || '').toLowerCase().trim().replace(/[^a-z0-9]+/g, '-')
      .replace(/^-+|-+$/g, '').slice(0, 60) || 'page';
  }
  function label(el) {
    return (el.innerText || el.textContent || el.getAttribute('title') ||
            el.getAttribute('aria-label') || el.getAttribute('alt') || '')
      .replace(/\s+/g, ' ').trim().slice(0, 200);
  }
  document.addEventListener('click', function (e) {
    if (e.button !== 0) return;
    var a = e.target.closest && e.target.closest('a[href], area[href]');
    if (!a) return;
    var raw = (a.getAttribute('href') || '').trim();
    var text = label(a);
    a.removeAttribute('target');
    window.__figment = { kind: 'link', text: text, href: a.href };
    var made = null;
    if (raw === '' || raw === '#' || /^javascript:/i.test(raw)) {
      made = '/' + slug(text);
    } else if (raw.charAt(0) === '#') {
      var id = decodeURIComponent(raw.slice(1));
      if (!document.getElementById(id) && !document.getElementsByName(id).length) made = '/' + slug(id);
    }
    if (made) {
      e.preventDefault();
      window.__figment.href = new URL(made, location.href).href;
      location.href = window.__figment.href;
    }
  }, true);
  document.addEventListener('submit', function (e) {
    var form = e.target, sub = e.submitter, fields = [];
    for (var i = 0; i < form.elements.length; i++) {
      var el = form.elements[i], type = (el.type || '').toLowerCase();
      if (!el.name || el.disabled) continue;
      if ((type === 'checkbox' || type === 'radio') && !el.checked) continue;
      if (['submit', 'button', 'image', 'reset'].indexOf(type) >= 0 && el !== sub) continue;
      if (type === 'file') { fields.push([el.name, '(a file)', type]); continue; }
      if (el.multiple && el.options) {
        var picked = [];
        for (var j = 0; j < el.options.length; j++) if (el.options[j].selected) picked.push(el.options[j].value);
        fields.push([el.name, picked.join(', '), type]);
        continue;
      }
      fields.push([el.name, String(el.value), type]);
    }
    form.removeAttribute('target');
    window.__figment = {
      kind: 'form', method: (form.getAttribute('method') || 'get').toLowerCase(),
      action: form.action, submitter: sub ? (sub.value || label(sub)) : '', fields: fields
    };
  }, true);
})();
"""


class _BlockNetwork(QWebEngineUrlRequestInterceptor):
    """Generated pages may reference images, fonts, scripts... none of it is real."""

    def interceptRequest(self, info) -> None:
        if info.requestUrl().scheme() not in ("data", "blob", "about"):
            info.block(True)


class BrowserPage(QWebEnginePage):
    # url, recorded click/submit info (or None)
    navigation_requested = Signal(str, object)

    def acceptNavigationRequest(self, url: QUrl, nav_type, is_main_frame: bool) -> bool:
        if url.scheme() == "data":
            return True  # our own setHtml()
        if not is_main_frame:
            return False  # no iframes into the imaginary web
        if nav_type == QWebEnginePage.NavigationType.NavigationTypeBackForward:
            return False  # history lives in the Journey, not in the engine
        target = url.toString(QUrl.ComponentFormattingOption.FullyEncoded)

        def got_info(raw):
            try:
                info = json.loads(raw) if raw else None
            except (TypeError, ValueError):
                info = None
            if info and info.get("kind") == "link" and info.get("href") != target:
                info = None  # stale: this navigation came from somewhere else
            self.navigation_requested.emit(target, info)

        self.runJavaScript(
            "(function(){var i=window.__figment; window.__figment=null; return JSON.stringify(i);})()",
            WORLD,
            got_info,
        )
        return False

    def createWindow(self, _type):
        return self  # popups and target=_blank navigate here instead


class BrowserView(QWebEngineView):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        # No storage name -> off the record: nothing survives the session.
        # Owned by the app so it outlives the page (Qt requires that order).
        self._profile = QWebEngineProfile(QApplication.instance())
        self._interceptor = _BlockNetwork(self._profile)
        self._profile.setUrlRequestInterceptor(self._interceptor)

        script = QWebEngineScript()
        script.setName("figment")
        script.setSourceCode(INJECTED_JS)
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(WORLD)
        script.setRunsOnSubFrames(False)
        self._profile.scripts().insert(script)

        self.browser_page = BrowserPage(self._profile, self)
        self.setPage(self.browser_page)
        settings = self.browser_page.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, False)
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows, False)
        self.browser_page.loadFinished.connect(lambda _ok: self.browser_page.history().clear())

        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._context_menu)

    def show_html(self, html: str, url: str) -> None:
        self.browser_page.setHtml(html, QUrl(url))

    def _context_menu(self, pos) -> None:
        menu = QMenu(self)
        for action in (QWebEnginePage.WebAction.Copy, QWebEnginePage.WebAction.SelectAll):
            menu.addAction(self.pageAction(action))
        menu.exec(self.mapToGlobal(pos))
