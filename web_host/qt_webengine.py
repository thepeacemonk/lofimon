"""
Optimized cross-platform QWebEngineView fallback backend.

Improvements over the legacy Lofi.Town / Focumon windows:
- Persistent profile stored cleanly under ``user_files/browser_profiles/<game_id>/``.
- Stops deleting GPUCache / Code Cache on every launch (avoids shader stutter).
- Uses OS-appropriate User-Agent instead of hardcoded macOS Chrome 120 everywhere.
- Lazy initialization and optional ``unload_on_hide`` to free RAM & stop audio.
- Explicit teardown in ``destroy()`` prevents Qt exit crashes.
"""

from __future__ import annotations

import os
import shutil

from ..core import safe_storage
from .base import BackendAvailability, GameWindowHandle


def _has_qwebengine() -> bool:
    try:
        from aqt.qt import QWebEngineView  # noqa: F401

        return True
    except Exception:
        return False


def check_availability() -> BackendAvailability:
    ok = _has_qwebengine()
    return BackendAvailability(
        "qt_webengine",
        "Embedded Qt WebEngine (Fallback)",
        available=ok,
        platform_match=True,
        detail=(
            "Built into Anki (Chromium). Universal fallback for macOS, Windows, and Linux."
            if ok
            else "QWebEngineView is not available in this Anki build."
        ),
    )


def clear_game_cache(game_id: str | None = None) -> int:
    """Safely clear HTTP/cache folders without deleting login cookies/storage."""
    base = os.path.join(safe_storage.user_files_dir(), "browser_profiles")
    if not os.path.isdir(base):
        return 0
    targets = [game_id] if game_id else os.listdir(base)
    removed = 0
    for name in targets:
        p = os.path.join(base, name)
        for cache_dir in ("cache", "GPUCache", "DawnCache", "Code Cache", "ShaderCache"):
            target = os.path.join(p, cache_dir)
            if os.path.isdir(target):
                try:
                    shutil.rmtree(target)
                    removed += 1
                except Exception:
                    pass
    return removed


class QtWebEngineGameWindow(GameWindowHandle):
    backend_id = "qt_webengine"
    backend_label = "Qt WebEngine"

    def __init__(
        self,
        game_id: str,
        title: str,
        url: str,
        *,
        always_on_top: bool = False,
        unload_on_hide: bool = True,
        parent=None,
    ) -> None:
        super().__init__(game_id, title, url, always_on_top=always_on_top, unload_on_hide=unload_on_hide)
        from aqt.qt import (
            QMainWindow,
            QUrl,
            QVBoxLayout,
            QWebEnginePage,
            QWebEngineProfile,
            QWebEngineSettings,
            QWebEngineView,
            QWidget,
            Qt,
        )

        self._destroyed = False
        handle = self

        class _HostWin(QMainWindow):
            def closeEvent(self, event) -> None:
                if handle._destroyed:
                    event.accept()
                    return
                handle.hide()
                event.ignore()

        self._win = _HostWin(parent)
        self._win.setWindowTitle(title)
        self._win.resize(1100, 750)
        if self.always_on_top:
            self._win.setWindowFlags(self._win.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)

        profile_dir = os.path.join(
            safe_storage.user_files_dir(), "browser_profiles", f"qt_{game_id}"
        )
        cache_dir = os.path.join(profile_dir, "cache")
        os.makedirs(profile_dir, exist_ok=True)
        os.makedirs(cache_dir, exist_ok=True)

        self._browser = QWebEngineView(self._win)
        self._profile = QWebEngineProfile(f"Lofimon_{game_id}", self._browser)
        self._profile.setPersistentStoragePath(profile_dir)
        self._profile.setCachePath(cache_dir)
        try:
            self._profile.setPersistentCookiesPolicy(
                QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies
            )
            self._profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.DiskHttpCache)
            self._profile.setHttpCacheMaximumSize(64 * 1024 * 1024)
        except Exception:
            pass

        self._page = QWebEnginePage(self._profile, self._browser)
        self._browser.setPage(self._page)

        settings = self._page.settings()
        for attr_name, val in (
            ("JavascriptEnabled", True),
            ("LocalStorageEnabled", True),
            ("AutoLoadImages", True),
            ("JavascriptCanOpenWindows", False),
            ("JavascriptCanAccessClipboard", True),
            ("WebGLEnabled", True),
            ("Accelerated2dCanvasEnabled", True),
            ("PlaybackRequiresUserGesture", False),
            ("FocusOnNavigationEnabled", True),
            ("AllowRunningInsecureContent", False),
            ("LocalContentCanAccessRemoteUrls", False),
        ):
            attr = getattr(QWebEngineSettings.WebAttribute, attr_name, None)
            if attr is not None:
                try:
                    settings.setAttribute(attr, val)
                except Exception:
                    pass

        self._browser.setUrl(QUrl(url))

        container = QWidget(self._win)
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._browser)
        self._win.setCentralWidget(container)

    def show(self) -> None:
        from aqt.qt import QUrl

        if self._destroyed:
            return
        if self.unload_on_hide and self._browser.url().toString() == "about:blank":
            self._browser.setUrl(QUrl(self.url))
        self._win.show()
        self._win.raise_()
        self._win.activateWindow()

    def hide(self) -> None:
        from aqt.qt import QUrl

        if self._destroyed:
            return
        if self.unload_on_hide and self._browser.url().toString() != "about:blank":
            self._browser.setUrl(QUrl("about:blank"))
        self._win.hide()

    def is_visible(self) -> bool:
        return not self._destroyed and self._win.isVisible()

    def navigate(self, url: str) -> None:
        from aqt.qt import QUrl

        self.url = url
        if not self._destroyed:
            self._browser.setUrl(QUrl(url))

    def reload(self) -> None:
        if not self._destroyed:
            self._browser.reload()

    def set_always_on_top(self, enabled: bool) -> None:
        from aqt.qt import Qt

        self.always_on_top = bool(enabled)
        if self._destroyed:
            return
        was_visible = self._win.isVisible()
        flags = self._win.windowFlags()
        if self.always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        else:
            flags &= ~Qt.WindowType.WindowStaysOnTopHint
        self._win.setWindowFlags(flags)
        if was_visible:
            self._win.show()

    def destroy(self) -> None:
        if self._destroyed:
            return
        self._destroyed = True
        try:
            self._browser.stop()
            self._browser.setPage(None)
            self._page.deleteLater()
            self._profile.deleteLater()
            self._browser.deleteLater()
        except Exception:
            pass
        try:
            self._win.deleteLater()
        except Exception:
            pass
