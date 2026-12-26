"""
Lightweight native Linux WebKitGTK host.

Runs ``gi.repository.WebKit2`` (4.1 or 4.0) inside an isolated helper process
controlled over stdin JSONL so GTK's main loop never conflicts with Anki's
PyQt6 event loop on X11 or Wayland.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from typing import Optional

from ..core import safe_storage
from .base import BackendAvailability, GameWindowHandle

_PROBE_SCRIPT = (
    "import gi\n"
    "for ver in ('4.1', '4.0'):\n"
    "    try:\n"
    "        gi.require_version('Gtk', '3.0')\n"
    "        gi.require_version('WebKit2', ver)\n"
    "        from gi.repository import Gtk, WebKit2\n"
    "        print('OK:' + ver)\n"
    "        break\n"
    "    except Exception:\n"
    "        pass\n"
)

_WORKER_SCRIPT = r"""
import json, os, sys, threading
import gi

gi.require_version("Gtk", "3.0")
ver = sys.argv[2]
gi.require_version("WebKit2", ver)
from gi.repository import GLib, Gtk, WebKit2

cfg = json.loads(sys.argv[1])
profile_dir = cfg["profile_dir"]
os.makedirs(profile_dir, exist_ok=True)

data_mgr = WebKit2.WebsiteDataManager(
    base_data_directory=profile_dir,
    base_cache_directory=os.path.join(profile_dir, "cache"),
)
ctx = WebKit2.WebContext.new_with_website_data_manager(data_mgr)
settings = WebKit2.Settings()
settings.set_enable_javascript(True)
settings.set_enable_webgl(True)
settings.set_media_playback_requires_user_gesture(False)

webview = WebKit2.WebView.new_with_context(ctx)
webview.set_settings(settings)

win = Gtk.Window(title=cfg["title"])
win.set_default_size(1100, 750)
win.set_keep_above(bool(cfg.get("always_on_top")))
win.add(webview)

def on_delete(widget, event):
    if cfg.get("unload_on_hide"):
        webview.load_uri("about:blank")
    widget.hide()
    return True

win.connect("delete-event", on_delete)
webview.load_uri(cfg["url"])
win.show_all()

def handle_cmd(cmd):
    action = cmd.get("action")
    if action == "show":
        if cfg.get("unload_on_hide") and webview.get_uri() in (None, "", "about:blank"):
            webview.load_uri(cfg["url"])
        win.show_all()
        win.present()
    elif action == "hide":
        if cfg.get("unload_on_hide"):
            webview.load_uri("about:blank")
        win.hide()
    elif action == "navigate":
        url = cmd.get("url", "about:blank")
        if url != "about:blank":
            cfg["url"] = url
        webview.load_uri(url)
    elif action == "reload":
        webview.reload()
    elif action == "on_top":
        win.set_keep_above(bool(cmd.get("value")))
    elif action == "quit":
        Gtk.main_quit()
    return False

def reader():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            cmd = json.loads(line)
        except Exception:
            continue
        GLib.idle_add(handle_cmd, cmd)
    GLib.idle_add(Gtk.main_quit)

threading.Thread(target=reader, daemon=True).start()
Gtk.main()
"""


def _find_python_with_webkit() -> tuple[Optional[str], Optional[str]]:
    if not sys.platform.startswith("linux"):
        return None, None
    candidates = [sys.executable]
    sys_py = shutil.which("python3")
    if sys_py and sys_py not in candidates:
        candidates.append(sys_py)
    for py in candidates:
        try:
            proc = subprocess.run(
                [py, "-c", _PROBE_SCRIPT],
                capture_output=True,
                text=True,
                timeout=3,
            )
            out = (proc.stdout or "").strip()
            if out.startswith("OK:"):
                return py, out.split(":", 1)[1].strip()
        except Exception:
            continue
    return None, None


def check_availability() -> BackendAvailability:
    if not sys.platform.startswith("linux"):
        return BackendAvailability(
            "webkitgtk",
            "Linux WebKitGTK",
            available=False,
            platform_match=False,
            detail="Linux only.",
        )
    py, ver = _find_python_with_webkit()
    if py and ver:
        return BackendAvailability(
            "webkitgtk",
            "Linux WebKitGTK",
            available=True,
            platform_match=True,
            detail=f"WebKit2GTK {ver} ready (isolated GTK helper process).",
            path=py,
        )
    return BackendAvailability(
        "webkitgtk",
        "Linux WebKitGTK",
        available=False,
        platform_match=True,
        detail="python3-gi / WebKit2GTK not found; using embedded QWebEngineView.",
    )


class LinuxWebKitGTKWindow(GameWindowHandle):
    """Lightweight WebKitGTK helper window controlled via stdin JSONL."""

    backend_id = "webkitgtk"
    backend_label = "WebKitGTK"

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
        py, ver = _find_python_with_webkit()
        if not py or not ver:
            raise RuntimeError("WebKitGTK is not available")
        self._python = py
        self._ver = ver
        self._proc: Optional[subprocess.Popen] = None
        self._visible = False
        self._profile = os.path.join(
            safe_storage.user_files_dir(), "browser_profiles", f"webkitgtk_{game_id}"
        )

    def _ensure_started(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            return
        payload = json.dumps({
            "title": self.title,
            "url": self.url,
            "always_on_top": self.always_on_top,
            "unload_on_hide": self.unload_on_hide,
            "profile_dir": self._profile,
        })
        self._proc = subprocess.Popen(
            [self._python, "-c", _WORKER_SCRIPT, payload, self._ver],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        self._visible = True

    def _send(self, payload: dict) -> None:
        if self._proc is None or self._proc.poll() is not None:
            return
        try:
            assert self._proc.stdin is not None
            self._proc.stdin.write(json.dumps(payload) + "\n")
            self._proc.stdin.flush()
        except Exception:
            pass

    def show(self) -> None:
        if self._proc is None or self._proc.poll() is not None:
            self._ensure_started()
            return
        self._send({"action": "show"})
        self._visible = True

    def hide(self) -> None:
        self._send({"action": "hide"})
        self._visible = False

    def is_visible(self) -> bool:
        return self._proc is not None and self._proc.poll() is None and self._visible

    def navigate(self, url: str) -> None:
        self.url = url
        self._send({"action": "navigate", "url": url})

    def reload(self) -> None:
        self._send({"action": "reload"})

    def set_always_on_top(self, enabled: bool) -> None:
        super().set_always_on_top(enabled)
        self._send({"action": "on_top", "value": self.always_on_top})

    def destroy(self) -> None:
        if self._proc is None:
            return
        if self._proc.poll() is None:
            self._send({"action": "quit"})
            try:
                self._proc.wait(timeout=2)
            except Exception:
                try:
                    self._proc.terminate()
                except Exception:
                    pass
        self._proc = None
        self._visible = False
