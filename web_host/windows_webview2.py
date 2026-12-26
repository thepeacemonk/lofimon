"""
Lightweight Windows WebView2 host.

Supports Microsoft Edge WebView2 via ``pywebview`` (in an isolated helper
subprocess so WebView2's Win32 event loop never stalls Anki's Qt loop), or
Microsoft Edge ``--app=`` mode with an isolated persistent ``--user-data-dir``
when WebView2 runtime/Edge is present.

Falls back cleanly to the optimized embedded ``QWebEngineView`` backend when
neither is available or when ``qt_webengine`` is selected.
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

_WEBVIEW2_GUID = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"


def _detect_webview2_runtime() -> Optional[str]:
    if sys.platform != "win32":
        return None
    try:
        import winreg

        for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            for sub in (
                rf"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{_WEBVIEW2_GUID}",
                rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{_WEBVIEW2_GUID}",
            ):
                try:
                    with winreg.OpenKey(root, sub) as key:
                        ver, _ = winreg.QueryValueEx(key, "pv")
                        if ver and ver != "0.0.0.0":
                            return str(ver)
                except OSError:
                    continue
    except Exception:
        pass
    return None


def _find_edge_exe() -> Optional[str]:
    if sys.platform != "win32":
        return None
    found = shutil.which("msedge") or shutil.which("msedge.exe")
    if found:
        return found
    for env_key in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
        base = os.environ.get(env_key, "")
        if not base:
            continue
        cand = os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe")
        if os.path.isfile(cand):
            return cand
    return None


def _has_pywebview() -> bool:
    try:
        import importlib.util

        return importlib.util.find_spec("webview") is not None
    except Exception:
        return False


def check_availability() -> BackendAvailability:
    if sys.platform != "win32":
        return BackendAvailability(
            "webview2",
            "Windows Edge WebView2",
            available=False,
            platform_match=False,
            detail="Windows only.",
        )
    rt = _detect_webview2_runtime()
    has_pv = _has_pywebview()
    edge = _find_edge_exe()
    if rt and has_pv:
        return BackendAvailability(
            "webview2",
            "Windows Edge WebView2",
            available=True,
            platform_match=True,
            detail=f"WebView2 Runtime {rt} + pywebview ready.",
        )
    if edge:
        detail = (
            f"Edge WebView2 runtime ({rt or 'Edge'}) detected; launching isolated app shell."
            " Install pywebview for deeper IPC control."
        )
        return BackendAvailability(
            "webview2",
            "Windows Edge WebView2",
            available=True,
            platform_match=True,
            detail=detail,
            path=edge,
        )
    return BackendAvailability(
        "webview2",
        "Windows Edge WebView2",
        available=False,
        platform_match=True,
        detail="WebView2 Runtime / Edge not found; using embedded QWebEngineView.",
    )


def _profile_dir(game_id: str) -> str:
    path = os.path.join(safe_storage.user_files_dir(), "browser_profiles", f"webview2_{game_id}")
    os.makedirs(path, exist_ok=True)
    return path


_PYWEBVIEW_WORKER = r"""
import json, sys, threading
import webview

cfg = json.loads(sys.argv[1])
win = webview.create_window(
    cfg["title"],
    cfg["url"],
    width=1100,
    height=750,
    on_top=bool(cfg.get("always_on_top")),
)

def reader():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            cmd = json.loads(line)
        except Exception:
            continue
        action = cmd.get("action")
        try:
            if action == "show":
                win.show()
                win.restore()
            elif action == "hide":
                if cfg.get("unload_on_hide"):
                    win.load_url("about:blank")
                win.hide()
            elif action == "navigate":
                win.load_url(cmd.get("url", "about:blank"))
            elif action == "reload":
                win.evaluate_js("location.reload()")
            elif action == "on_top":
                win.on_top = bool(cmd.get("value"))
            elif action == "quit":
                win.destroy()
                return
        except Exception:
            pass

t = threading.Thread(target=reader, daemon=True)
t.start()
webview.start(gui="edgechromium", private_mode=False, storage_path=cfg["profile_dir"])
"""


class WindowsWebView2Window(GameWindowHandle):
    """Lightweight WebView2 window (pywebview helper or isolated Edge app mode)."""

    backend_id = "webview2"
    backend_label = "Edge WebView2"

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
        self._proc: Optional[subprocess.Popen] = None
        self._mode = "pywebview" if (_detect_webview2_runtime() and _has_pywebview()) else "edge_app"
        self._visible = False
        self._profile = _profile_dir(game_id)

    def _ensure_started(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            return
        if self._mode == "pywebview":
            payload = json.dumps({
                "title": self.title,
                "url": self.url,
                "always_on_top": self.always_on_top,
                "unload_on_hide": self.unload_on_hide,
                "profile_dir": self._profile,
            })
            self._proc = subprocess.Popen(
                [sys.executable, "-c", _PYWEBVIEW_WORKER, payload],
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self._visible = True
            return

        edge = _find_edge_exe()
        if not edge:
            raise RuntimeError("Microsoft Edge not found")
        args = [
            edge,
            f"--app={self.url}",
            f"--user-data-dir={self._profile}",
            "--no-first-run",
            "--disable-sync",
            "--disable-extensions",
            "--window-size=1100,750",
        ]
        self._proc = subprocess.Popen(
            args,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self._visible = True

    def _send(self, payload: dict) -> None:
        if self._mode != "pywebview" or self._proc is None or self._proc.poll() is not None:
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
        if self._mode == "pywebview":
            if self.unload_on_hide:
                self._send({"action": "navigate", "url": self.url})
            self._send({"action": "show"})
        self._visible = True

    def hide(self) -> None:
        if self._mode == "pywebview":
            self._send({"action": "hide"})
        else:
            self.destroy()
        self._visible = False

    def is_visible(self) -> bool:
        return self._proc is not None and self._proc.poll() is None and self._visible

    def navigate(self, url: str) -> None:
        self.url = url
        if self._mode == "pywebview":
            self._send({"action": "navigate", "url": url})

    def reload(self) -> None:
        if self._mode == "pywebview":
            self._send({"action": "reload"})

    def set_always_on_top(self, enabled: bool) -> None:
        super().set_always_on_top(enabled)
        if self._mode == "pywebview":
            self._send({"action": "on_top", "value": self.always_on_top})

    def destroy(self) -> None:
        if self._proc is None:
            return
        if self._mode == "pywebview" and self._proc.poll() is None:
            self._send({"action": "quit"})
        try:
            self._proc.terminate()
        except Exception:
            pass
        self._proc = None
        self._visible = False
