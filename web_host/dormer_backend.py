"""
Optional macOS backend for danielwh2/dormer (v2.0.0-preview.1 C ABI v2).

Dormer embeds a native WebKit WKWebView with Blood-validated JSON-RPC tools.
It requires macOS 14+ on Apple Silicon and a compiled ``libdormer.dylib``
(there are no prebuilt GitHub releases as of v2.0.0-preview.1).

Discovery order:
1. User-configured path (``general.dormer_path``) — directory or dylib path
2. ``<addon>/vendor/dormer/lib/libdormer.dylib``
3. ``<addon>/vendor/dormer/libdormer.dylib``
4. ``DORMER_LIB`` / ``DORMER_HOME`` environment variables

If Dormer is missing or ABI validation fails, ``web_host`` automatically falls
back to the built-in zero-dependency macOS ``WKWebView`` backend.
"""

from __future__ import annotations

import ctypes
import json
import os
import platform
import shutil
import sys
import uuid
from typing import Optional

from .base import BackendAvailability, GameWindowHandle


def _addon_root() -> str:
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _candidate_dylib_paths(configured_path: str = "") -> list[str]:
    out: list[str] = []
    raw = str(configured_path or "").strip()
    if raw:
        expanded = os.path.expanduser(raw)
        if os.path.isfile(expanded):
            out.append(expanded)
        else:
            out.extend([
                os.path.join(expanded, "lib", "libdormer.dylib"),
                os.path.join(expanded, "build", "libdormer.dylib"),
                os.path.join(expanded, "libdormer.dylib"),
            ])
    for env_var in ("DORMER_LIB", "DORMER_HOME"):
        val = os.environ.get(env_var, "").strip()
        if val:
            if os.path.isfile(val):
                out.append(val)
            else:
                out.extend([
                    os.path.join(val, "lib", "libdormer.dylib"),
                    os.path.join(val, "build", "libdormer.dylib"),
                    os.path.join(val, "libdormer.dylib"),
                ])
    vendor = os.path.join(_addon_root(), "vendor", "dormer")
    out.extend([
        os.path.join(vendor, "lib", "libdormer.dylib"),
        os.path.join(vendor, "build", "libdormer.dylib"),
        os.path.join(vendor, "libdormer.dylib"),
    ])
    return out


def find_dormer_dylib(configured_path: str = "") -> Optional[str]:
    for path in _candidate_dylib_paths(configured_path):
        if os.path.isfile(path):
            return path
    return None


def find_dormer_cli(configured_path: str = "") -> Optional[str]:
    raw = str(configured_path or "").strip()
    if raw:
        expanded = os.path.expanduser(raw)
        for cand in (
            os.path.join(expanded, "bin", "dormer"),
            os.path.join(expanded, "build", "dormer"),
        ):
            if os.path.isfile(cand) and os.access(cand, os.X_OK):
                return cand
    vendor = os.path.join(_addon_root(), "vendor", "dormer")
    for cand in (
        os.path.join(vendor, "bin", "dormer"),
        os.path.join(vendor, "build", "dormer"),
    ):
        if os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    return shutil.which("dormer")


def check_availability(configured_path: str = "") -> BackendAvailability:
    is_mac = sys.platform == "darwin"
    is_arm = platform.machine() == "arm64"
    if not is_mac:
        return BackendAvailability(
            "dormer",
            "Dormer (macOS WebKit Engine)",
            available=False,
            platform_match=False,
            detail="macOS 14+ Apple Silicon only.",
        )
    if not is_arm:
        return BackendAvailability(
            "dormer",
            "Dormer (macOS WebKit Engine)",
            available=False,
            platform_match=False,
            detail="Requires Apple Silicon (arm64).",
        )
    dylib = find_dormer_dylib(configured_path)
    if dylib:
        try:
            lib = ctypes.CDLL(dylib)
            ver_fn = lib.dormer_version
            ver_fn.restype = ctypes.c_int32
            abi = int(ver_fn())
            if abi == 2:
                return BackendAvailability(
                    "dormer",
                    "Dormer (macOS WebKit Engine)",
                    available=True,
                    platform_match=True,
                    detail=f"Ready (ABI v{abi}).",
                    path=dylib,
                )
            return BackendAvailability(
                "dormer",
                "Dormer (macOS WebKit Engine)",
                available=False,
                platform_match=True,
                detail=f"Incompatible Dormer ABI v{abi} (expected v2).",
                path=dylib,
            )
        except Exception as exc:
            return BackendAvailability(
                "dormer",
                "Dormer (macOS WebKit Engine)",
                available=False,
                platform_match=True,
                detail=f"Failed loading libdormer.dylib: {exc}",
                path=dylib,
            )
    cli = find_dormer_cli(configured_path)
    hint = (
        "CLI found, but libdormer.dylib is required for embedded view."
        if cli
        else "Build danielwh2/dormer (v2.0.0-preview.1) and place libdormer.dylib in vendor/dormer/lib/ or set its path below."
    )
    return BackendAvailability(
        "dormer",
        "Dormer (macOS WebKit Engine)",
        available=False,
        platform_match=True,
        detail=hint,
        path=cli or "",
    )


class _DormerRuntime:
    """Process-wide singleton wrapper around libdormer.dylib (ABI v2)."""

    _instance: Optional["_DormerRuntime"] = None

    def __init__(self, dylib_path: str) -> None:
        self.path = dylib_path
        self.lib = ctypes.CDLL(dylib_path)
        self._entered = False
        self._configure_symbols()

        if self.lib.dormer_version() != 2:
            raise RuntimeError("Dormer ABI mismatch (expected version 2)")

        enter_rc = int(self.lib.blood_thread_enter())
        if enter_rc != 0:
            raise RuntimeError(f"blood_thread_enter() failed with code {enter_rc}")
        self._entered = True

    def _configure_symbols(self) -> None:
        self.lib.dormer_version.restype = ctypes.c_int32
        self.lib.dormer_version.argtypes = []

        self.lib.blood_thread_enter.restype = ctypes.c_int32
        self.lib.blood_thread_enter.argtypes = []

        self.lib.blood_thread_leave.restype = None
        self.lib.blood_thread_leave.argtypes = []

        self.lib.dormer_call.restype = ctypes.c_size_t
        self.lib.dormer_call.argtypes = [
            ctypes.c_char_p,
            ctypes.c_size_t,
            ctypes.c_char_p,
            ctypes.c_size_t,
            ctypes.c_void_p,
            ctypes.c_size_t,
        ]

        self.lib.dormer_read.restype = ctypes.c_size_t
        self.lib.dormer_read.argtypes = [ctypes.c_void_p, ctypes.c_size_t]

        self.lib.dormer_view.restype = ctypes.c_void_p
        self.lib.dormer_view.argtypes = [ctypes.c_char_p, ctypes.c_size_t]

        try:
            self.lib.blood_last_trap_msg.restype = ctypes.c_char_p
            self.lib.blood_last_trap_msg.argtypes = []
        except AttributeError:
            pass

    @classmethod
    def get(cls, dylib_path: str) -> "_DormerRuntime":
        if cls._instance is None or cls._instance.path != dylib_path:
            cls._instance = cls(dylib_path)
        return cls._instance

    def call(self, name: str, args: dict) -> dict:
        name_b = name.encode("utf-8")
        args_b = json.dumps(args or {}, ensure_ascii=False).encode("utf-8")
        buf_size = 65536
        buf = ctypes.create_string_buffer(buf_size)
        needed = int(self.lib.dormer_call(name_b, len(name_b), args_b, len(args_b), buf, buf_size))
        if needed == 0:
            trap = ""
            try:
                raw = self.lib.blood_last_trap_msg()
                if raw:
                    trap = raw.decode("utf-8", errors="replace")
            except Exception:
                pass
            raise RuntimeError(f"Dormer call '{name}' failed: {trap or 'ABI error'}")
        if needed > buf_size:
            big_buf = ctypes.create_string_buffer(needed)
            self.lib.dormer_read(big_buf, needed)
            payload = big_buf.raw[:needed]
        else:
            payload = buf.raw[:needed]
        return json.loads(payload.decode("utf-8", errors="replace"))

    def view_ptr(self, tab_id: str) -> int:
        tab_b = tab_id.encode("utf-8")
        ptr = self.lib.dormer_view(tab_b, len(tab_b))
        return int(ptr or 0)


class DormerWindow(GameWindowHandle):
    """Qt host window embedding a borrowed Dormer WKWebView NSView on macOS."""

    backend_id = "dormer"
    backend_label = "Dormer (WebKit)"

    def __init__(
        self,
        game_id: str,
        title: str,
        url: str,
        *,
        dylib_path: str,
        always_on_top: bool = False,
        unload_on_hide: bool = True,
        parent=None,
    ) -> None:
        super().__init__(game_id, title, url, always_on_top=always_on_top, unload_on_hide=unload_on_hide)
        from aqt.qt import QMainWindow, Qt, QWidget
        from . import macos_wkwebview

        self._rt = _DormerRuntime.get(dylib_path)
        self._tab_id = f"lofimon_{game_id}"
        self._profile_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"lofimon://{game_id}"))
        self._destroyed = False
        self._loaded_url = ""
        self._objc = macos_wkwebview._ObjCBridge.get()

        # Open tab offscreen (open:false) so we can borrow its WKWebView NSView.
        res = self._rt.call(
            "preview_open",
            {
                "tabId": self._tab_id,
                "url": url,
                "open": False,
                "safari": True,
                "profile": self._profile_id,
            },
        )
        if isinstance(res, dict) and res.get("error"):
            raise RuntimeError(str(res["error"]))
        self._loaded_url = url

        self._view_ptr = self._rt.view_ptr(self._tab_id)
        if not self._view_ptr:
            try:
                self._rt.call("preview_close", {"tabId": self._tab_id})
            except Exception:
                pass
            raise RuntimeError("dormer_view() returned NULL")

        self._win = _HostMainWindow(self, parent)
        self._win.setWindowTitle(title)
        self._win.resize(1100, 750)
        if self.always_on_top:
            self._win.setWindowFlags(self._win.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)

        self._container = _NativeViewHost(self._objc, self._view_ptr, self._win)
        self._win.setCentralWidget(self._container)
        self._container.attach()

    def show(self) -> None:
        if self._destroyed:
            return
        if self.unload_on_hide and self._loaded_url == "about:blank":
            self.navigate(self.url)
        self._win.show()
        self._win.raise_()
        self._win.activateWindow()
        self._container.sync_frame()

    def hide(self) -> None:
        if self._destroyed:
            return
        if self.unload_on_hide and self._loaded_url != "about:blank":
            try:
                self._rt.call("preview_navigate", {"tabId": self._tab_id, "url": "about:blank"})
                self._loaded_url = "about:blank"
            except Exception:
                pass
        self._win.hide()

    def is_visible(self) -> bool:
        return not self._destroyed and self._win.isVisible()

    def navigate(self, url: str) -> None:
        self.url = url
        if self._destroyed:
            return
        try:
            self._rt.call("preview_navigate", {"tabId": self._tab_id, "url": url})
            self._loaded_url = url
        except Exception as exc:
            print(f"[Lofimon] Dormer navigate error: {exc}")

    def reload(self) -> None:
        if self._destroyed:
            return
        try:
            self._rt.call("preview_reload", {"tabId": self._tab_id})
        except Exception:
            self.navigate(self.url)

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
            self._container.sync_frame()

    def destroy(self) -> None:
        if self._destroyed:
            return
        self._destroyed = True
        try:
            self._container.detach()
        except Exception:
            pass
        try:
            self._rt.call("preview_close", {"tabId": self._tab_id})
        except Exception:
            pass
        try:
            self._win.deleteLater()
        except Exception:
            pass


def _make_qt_classes():
    from aqt.qt import QMainWindow, QWidget

    class _HostMainWindow(QMainWindow):
        def __init__(self, handle: DormerWindow, parent=None) -> None:
            super().__init__(parent)
            self._handle = handle

        def closeEvent(self, event) -> None:
            if self._handle._destroyed:
                event.accept()
                return
            self._handle.hide()
            event.ignore()

        def resizeEvent(self, event) -> None:
            super().resizeEvent(event)
            if hasattr(self._handle, "_container"):
                self._handle._container.sync_frame()

    class _NativeViewHost(QWidget):
        def __init__(self, objc_bridge, child_nsview_ptr: int, parent=None) -> None:
            super().__init__(parent)
            self._objc = objc_bridge
            self._child_ptr = int(child_nsview_ptr)
            self._attached = False

        def attach(self) -> None:
            if self._attached or not self._child_ptr:
                return
            host_ptr = int(self.winId())
            if host_ptr:
                self._objc.attach_subview(host_ptr, self._child_ptr)
                self._attached = True
                self.sync_frame()

        def detach(self) -> None:
            if self._attached and self._child_ptr:
                self._objc.remove_from_superview(self._child_ptr)
                self._attached = False

        def sync_frame(self) -> None:
            if self._attached and self._child_ptr:
                host_ptr = int(self.winId())
                if host_ptr:
                    self._objc.fit_subview_to_host(host_ptr, self._child_ptr)

        def resizeEvent(self, event) -> None:
            super().resizeEvent(event)
            self.sync_frame()

        def showEvent(self, event) -> None:
            super().showEvent(event)
            if not self._attached:
                self.attach()
            else:
                self.sync_frame()

    return _HostMainWindow, _NativeViewHost


_HostMainWindow = None
_NativeViewHost = None


def _ensure_qt_classes():
    global _HostMainWindow, _NativeViewHost
    if _HostMainWindow is None:
        _HostMainWindow, _NativeViewHost = _make_qt_classes()
    return _HostMainWindow, _NativeViewHost


# Ensure DormerWindow picks up lazy Qt classes when instantiated
_orig_init = DormerWindow.__init__


def _wrapped_init(self, *args, **kwargs):
    _ensure_qt_classes()
    return _orig_init(self, *args, **kwargs)


DormerWindow.__init__ = _wrapped_init  # type: ignore[method-assign]
