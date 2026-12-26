"""
Cross-platform lightweight webview factory for Lofimon.

Selection priority in ``auto`` mode:
- macOS   : Dormer (if libdormer.dylib v2 present) -> Native WKWebView (ctypes) -> QWebEngineView
- Windows : Edge WebView2 (pywebview / isolated Edge app) -> QWebEngineView
- Linux   : WebKitGTK (isolated GTK helper) -> QWebEngineView
"""

from __future__ import annotations

import platform
import sys
from typing import Dict, List

from ..core import config
from . import dormer_backend, linux_webkitgtk, macos_wkwebview, qt_webengine, windows_webview2
from .base import GameWindowHandle

_LIVE_WINDOWS: Dict[str, GameWindowHandle] = {}


def detect_available_backends(dormer_path: str | None = None) -> List[dict]:
    if dormer_path is None:
        dormer_path = str(config.store.get_path("general.dormer_path", "") or "")
    items = [
        dormer_backend.check_availability(dormer_path).to_dict(),
        macos_wkwebview.check_availability().to_dict(),
        windows_webview2.check_availability().to_dict(),
        linux_webkitgtk.check_availability().to_dict(),
        qt_webengine.check_availability().to_dict(),
    ]
    return items


def resolve_active_backend_id(preference: str | None = None, dormer_path: str | None = None) -> str:
    pref = str(preference or config.store.get_path("general.engine_preference", "auto") or "auto").lower()
    if dormer_path is None:
        dormer_path = str(config.store.get_path("general.dormer_path", "") or "")

    avail = {item["id"]: item["available"] for item in detect_available_backends(dormer_path)}

    if pref == "dormer" and avail.get("dormer"):
        return "dormer"
    if pref == "native":
        if sys.platform == "darwin" and avail.get("wkwebview"):
            return "wkwebview"
        if sys.platform == "win32" and avail.get("webview2"):
            return "webview2"
        if sys.platform.startswith("linux") and avail.get("webkitgtk"):
            return "webkitgtk"
    if pref == "qt_webengine" and avail.get("qt_webengine"):
        return "qt_webengine"

    # Auto selection per OS
    if sys.platform == "darwin":
        if avail.get("dormer"):
            return "dormer"
        if avail.get("wkwebview"):
            return "wkwebview"
    elif sys.platform == "win32":
        if avail.get("webview2"):
            return "webview2"
    elif sys.platform.startswith("linux"):
        if avail.get("webkitgtk"):
            return "webkitgtk"
    return "qt_webengine"


def platform_summary() -> dict:
    dormer_path = str(config.store.get_path("general.dormer_path", "") or "")
    pref = str(config.store.get_path("general.engine_preference", "auto") or "auto")
    active = resolve_active_backend_id(pref, dormer_path)
    return {
        "os": sys.platform,
        "machine": platform.machine(),
        "preference": pref,
        "active_backend": active,
        "backends": detect_available_backends(dormer_path),
    }


def _construct_window(
    backend_id: str,
    game_id: str,
    title: str,
    url: str,
    *,
    always_on_top: bool,
    unload_on_hide: bool,
    parent=None,
) -> GameWindowHandle:
    dormer_path = str(config.store.get_path("general.dormer_path", "") or "")
    if backend_id == "dormer":
        dylib = dormer_backend.find_dormer_dylib(dormer_path)
        if not dylib:
            raise RuntimeError("Dormer library not found")
        return dormer_backend.DormerWindow(
            game_id,
            title,
            url,
            dylib_path=dylib,
            always_on_top=always_on_top,
            unload_on_hide=unload_on_hide,
            parent=parent,
        )
    if backend_id == "wkwebview":
        return macos_wkwebview.MacWKWebViewWindow(
            game_id,
            title,
            url,
            always_on_top=always_on_top,
            unload_on_hide=unload_on_hide,
            parent=parent,
        )
    if backend_id == "webview2":
        return windows_webview2.WindowsWebView2Window(
            game_id,
            title,
            url,
            always_on_top=always_on_top,
            unload_on_hide=unload_on_hide,
            parent=parent,
        )
    if backend_id == "webkitgtk":
        return linux_webkitgtk.LinuxWebKitGTKWindow(
            game_id,
            title,
            url,
            always_on_top=always_on_top,
            unload_on_hide=unload_on_hide,
            parent=parent,
        )
    return qt_webengine.QtWebEngineGameWindow(
        game_id,
        title,
        url,
        always_on_top=always_on_top,
        unload_on_hide=unload_on_hide,
        parent=parent,
    )


def get_or_create_window(
    game_id: str,
    title: str,
    url: str,
    *,
    always_on_top: bool = False,
    unload_on_hide: bool = True,
    parent=None,
) -> GameWindowHandle:
    target_backend = resolve_active_backend_id()
    existing = _LIVE_WINDOWS.get(game_id)
    if existing is not None:
        if existing.backend_id == target_backend:
            existing.set_always_on_top(always_on_top)
            existing.set_unload_on_hide(unload_on_hide)
            return existing
        existing.destroy()
        _LIVE_WINDOWS.pop(game_id, None)

    # Try selected backend, then gracefully fall back through native -> qt_webengine
    fallback_order = [target_backend]
    if sys.platform == "darwin" and "wkwebview" not in fallback_order:
        fallback_order.append("wkwebview")
    if "qt_webengine" not in fallback_order:
        fallback_order.append("qt_webengine")

    last_exc = None
    for bid in fallback_order:
        try:
            win = _construct_window(
                bid,
                game_id,
                title,
                url,
                always_on_top=always_on_top,
                unload_on_hide=unload_on_hide,
                parent=parent,
            )
            _LIVE_WINDOWS[game_id] = win
            return win
        except Exception as exc:
            last_exc = exc
            print(f"[Lofimon] backend '{bid}' failed for {game_id}: {exc}; trying fallback...")

    raise RuntimeError(f"Could not open web host for {title}: {last_exc}")


def destroy_all_windows() -> None:
    for gid, win in list(_LIVE_WINDOWS.items()):
        try:
            win.destroy()
        except Exception:
            pass
        _LIVE_WINDOWS.pop(gid, None)


def clear_all_caches() -> int:
    return qt_webengine.clear_game_cache()
