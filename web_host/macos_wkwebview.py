"""
Zero-dependency native macOS WKWebView host using ctypes + Objective-C runtime.

Uses Apple's built-in ``WebKit.framework`` and ``AppKit.framework`` directly so
macOS users get fast, low-memory hardware-accelerated WebKit rendering inside
Anki without spawning Chromium or needing any compiler/external binary.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import sys
import uuid
from typing import Optional

from .base import BackendAvailability, GameWindowHandle

# NSView autoresizing mask: NSViewWidthSizable (2) | NSViewHeightSizable (16)
_NS_VIEW_AUTORESIZE = 18


class _CGPoint(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]


class _CGSize(ctypes.Structure):
    _fields_ = [("width", ctypes.c_double), ("height", ctypes.c_double)]


class _CGRect(ctypes.Structure):
    _fields_ = [("origin", _CGPoint), ("size", _CGSize)]


class _ObjCBridge:
    """Typed objc_msgSend wrappers (safe for both arm64 and x86_64 macOS ABI)."""

    _instance: Optional["_ObjCBridge"] = None

    def __init__(self) -> None:
        if sys.platform != "darwin":
            raise RuntimeError("WKWebView backend requires macOS")

        objc_path = ctypes.util.find_library("objc")
        if not objc_path:
            raise RuntimeError("libobjc not found")
        self.objc = ctypes.CDLL(objc_path)
        self.foundation = ctypes.CDLL("/System/Library/Frameworks/Foundation.framework/Foundation")
        self.appkit = ctypes.CDLL("/System/Library/Frameworks/AppKit.framework/AppKit")
        self.webkit = ctypes.CDLL("/System/Library/Frameworks/WebKit.framework/WebKit")

        self.objc.objc_getClass.restype = ctypes.c_void_p
        self.objc.objc_getClass.argtypes = [ctypes.c_char_p]

        self.objc.sel_registerName.restype = ctypes.c_void_p
        self.objc.sel_registerName.argtypes = [ctypes.c_char_p]

        self._msg_addr = ctypes.cast(self.objc.objc_msgSend, ctypes.c_void_p).value

        # Strongly typed call sites (critical on arm64!)
        self._send_p = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(self._msg_addr)
        self._send_p_p = ctypes.CFUNCTYPE(
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p
        )(self._msg_addr)
        self._send_p_s = ctypes.CFUNCTYPE(
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p
        )(self._msg_addr)
        self._send_p_rect_p = ctypes.CFUNCTYPE(
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, _CGRect, ctypes.c_void_p
        )(self._msg_addr)
        self._send_v = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p)(self._msg_addr)
        self._send_v_p = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(self._msg_addr)
        self._send_v_u64 = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint64)(self._msg_addr)
        self._send_v_b = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_bool)(self._msg_addr)
        self._send_v_rect = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, _CGRect)(self._msg_addr)
        self._send_b_p = ctypes.CFUNCTYPE(
            ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p
        )(self._msg_addr)
        self._send_rect = ctypes.CFUNCTYPE(_CGRect, ctypes.c_void_p, ctypes.c_void_p)(self._msg_addr)

        # Common selectors
        self.sel_alloc = self.sel(b"alloc")
        self.sel_init = self.sel(b"init")
        self.sel_release = self.sel(b"release")
        self.sel_responds = self.sel(b"respondsToSelector:")
        self.sel_bounds = self.sel(b"bounds")
        self.sel_set_frame = self.sel(b"setFrame:")
        self.sel_set_mask = self.sel(b"setAutoresizingMask:")
        self.sel_add_subview = self.sel(b"addSubview:")
        self.sel_remove_super = self.sel(b"removeFromSuperview")
        self.sel_string_utf8 = self.sel(b"stringWithUTF8String:")
        self.sel_url_with_str = self.sel(b"URLWithString:")
        self.sel_req_with_url = self.sel(b"requestWithURL:")
        self.sel_init_uuid = self.sel(b"initWithUUIDString:")
        self.sel_default_store = self.sel(b"defaultDataStore")
        self.sel_store_for_id = self.sel(b"dataStoreForIdentifier:")
        self.sel_set_store = self.sel(b"setWebsiteDataStore:")
        self.sel_set_media_action = self.sel(b"setMediaTypesRequiringUserActionForPlayback:")
        self.sel_set_inline_media = self.sel(b"setAllowsInlineMediaPlayback:")
        self.sel_set_app_name = self.sel(b"setApplicationNameForUserAgent:")
        self.sel_init_frame_cfg = self.sel(b"initWithFrame:configuration:")
        self.sel_load_req = self.sel(b"loadRequest:")
        self.sel_reload = self.sel(b"reload")
        self.sel_stop = self.sel(b"stopLoading")
        self.sel_set_inspectable = self.sel(b"setInspectable:")
        self.sel_prefs = self.sel(b"preferences")
        self.sel_set_js_open = self.sel(b"setJavaScriptCanOpenWindowsAutomatically:")

    @classmethod
    def get(cls) -> "_ObjCBridge":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def cls(self, name: bytes) -> int:
        ptr = self.objc.objc_getClass(name)
        if not ptr:
            raise RuntimeError(f"Objective-C class {name.decode()} not found")
        return int(ptr)

    def sel(self, name: bytes) -> int:
        return int(self.objc.sel_registerName(name))

    def nsstring(self, text: str) -> int:
        ns_str_cls = self.cls(b"NSString")
        return int(self._send_p_s(ns_str_cls, self.sel_string_utf8, text.encode("utf-8")) or 0)

    def responds(self, obj: int, selector: int) -> bool:
        return bool(obj and self._send_b_p(obj, self.sel_responds, selector))

    def create_wkwebview(self, profile_key: str, width: float = 1100.0, height: float = 750.0) -> int:
        cfg_cls = self.cls(b"WKWebViewConfiguration")
        cfg = int(self._send_p(self._send_p(cfg_cls, self.sel_alloc), self.sel_init) or 0)
        if not cfg:
            raise RuntimeError("Failed to allocate WKWebViewConfiguration")

        # Persistent per-game data store when macOS supports dataStoreForIdentifier: (macOS 14+)
        store_cls = self.cls(b"WKWebsiteDataStore")
        store_ptr = 0
        if self.responds(store_cls, self.sel_store_for_id):
            uid_str = str(uuid.uuid5(uuid.NAMESPACE_URL, f"lofimon://{profile_key}"))
            ns_uid_str = self.nsstring(uid_str)
            uuid_cls = self.cls(b"NSUUID")
            ns_uuid = int(
                self._send_p_p(self._send_p(uuid_cls, self.sel_alloc), self.sel_init_uuid, ns_uid_str) or 0
            )
            if ns_uuid:
                try:
                    store_ptr = int(self._send_p_p(store_cls, self.sel_store_for_id, ns_uuid) or 0)
                except Exception:
                    store_ptr = 0
                finally:
                    self._send_v(ns_uuid, self.sel_release)
        if not store_ptr:
            store_ptr = int(self._send_p(store_cls, self.sel_default_store) or 0)
        if store_ptr:
            self._send_v_p(cfg, self.sel_set_store, store_ptr)

        # Allow audio/video playback without extra gesture blockers (important for lofi.town)
        if self.responds(cfg, self.sel_set_media_action):
            self._send_v_u64(cfg, self.sel_set_media_action, 0)
        if self.responds(cfg, self.sel_set_inline_media):
            self._send_v_b(cfg, self.sel_set_inline_media, True)
        if self.responds(cfg, self.sel_set_app_name):
            ua_suffix = self.nsstring("Version/18.0 Safari/605.1.15")
            if ua_suffix:
                self._send_v_p(cfg, self.sel_set_app_name, ua_suffix)

        try:
            prefs = int(self._send_p(cfg, self.sel_prefs) or 0)
            if prefs and self.responds(prefs, self.sel_set_js_open):
                self._send_v_b(prefs, self.sel_set_js_open, False)
        except Exception:
            pass

        frame = _CGRect(_CGPoint(0.0, 0.0), _CGSize(float(width), float(height)))
        wk_cls = self.cls(b"WKWebView")
        wk_alloc = int(self._send_p(wk_cls, self.sel_alloc) or 0)
        webview = int(self._send_p_rect_p(wk_alloc, self.sel_init_frame_cfg, frame, cfg) or 0)
        self._send_v(cfg, self.sel_release)
        if not webview:
            raise RuntimeError("Failed to initialize WKWebView")

        self._send_v_u64(webview, self.sel_set_mask, _NS_VIEW_AUTORESIZE)
        if self.responds(webview, self.sel_set_inspectable):
            self._send_v_b(webview, self.sel_set_inspectable, False)
        return webview

    def load_url(self, webview: int, url: str) -> None:
        if not webview:
            return
        ns_url_str = self.nsstring(url)
        url_cls = self.cls(b"NSURL")
        ns_url = int(self._send_p_p(url_cls, self.sel_url_with_str, ns_url_str) or 0)
        if not ns_url:
            return
        req_cls = self.cls(b"NSURLRequest")
        ns_req = int(self._send_p_p(req_cls, self.sel_req_with_url, ns_url) or 0)
        if ns_req:
            self._send_p_p(webview, self.sel_load_req, ns_req)

    def reload(self, webview: int) -> None:
        if webview:
            self._send_p(webview, self.sel_reload)

    def stop_loading(self, webview: int) -> None:
        if webview:
            self._send_v(webview, self.sel_stop)

    def attach_subview(self, host_nsview: int, child_nsview: int) -> None:
        if host_nsview and child_nsview:
            self._send_v_p(host_nsview, self.sel_add_subview, child_nsview)
            self._send_v_u64(child_nsview, self.sel_set_mask, _NS_VIEW_AUTORESIZE)
            self.fit_subview_to_host(host_nsview, child_nsview)

    def fit_subview_to_host(self, host_nsview: int, child_nsview: int) -> None:
        if host_nsview and child_nsview:
            bounds = self._send_rect(host_nsview, self.sel_bounds)
            self._send_v_rect(child_nsview, self.sel_set_frame, bounds)

    def remove_from_superview(self, child_nsview: int) -> None:
        if child_nsview:
            self._send_v(child_nsview, self.sel_remove_super)

    def release(self, obj: int) -> None:
        if obj:
            self._send_v(obj, self.sel_release)


def check_availability() -> BackendAvailability:
    if sys.platform != "darwin":
        return BackendAvailability(
            "wkwebview",
            "Native macOS WKWebView",
            available=False,
            platform_match=False,
            detail="macOS only.",
        )
    try:
        bridge = _ObjCBridge.get()
        bridge.cls(b"WKWebView")
        return BackendAvailability(
            "wkwebview",
            "Native macOS WKWebView",
            available=True,
            platform_match=True,
            detail="Built-in WebKit.framework via ctypes (zero external deps, low RAM).",
        )
    except Exception as exc:
        return BackendAvailability(
            "wkwebview",
            "Native macOS WKWebView",
            available=False,
            platform_match=True,
            detail=f"Unavailable: {exc}",
        )


class MacWKWebViewWindow(GameWindowHandle):
    """Lightweight Qt window hosting a native Apple WKWebView."""

    backend_id = "wkwebview"
    backend_label = "Native WKWebView"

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
        from aqt.qt import QMainWindow, Qt, QWidget

        self._objc = _ObjCBridge.get()
        self._destroyed = False
        self._loaded_url = ""
        self._webview = self._objc.create_wkwebview(game_id, 1100.0, 750.0)

        objc = self._objc
        handle = self

        class _HostWin(QMainWindow):
            def closeEvent(self, event) -> None:
                if handle._destroyed:
                    event.accept()
                    return
                handle.hide()
                event.ignore()

            def resizeEvent(self, event) -> None:
                super().resizeEvent(event)
                container.sync_frame()

        class _WKContainer(QWidget):
            def __init__(self, p=None) -> None:
                super().__init__(p)
                self._attached = False
                self.setAttribute(Qt.WidgetAttribute.WA_NativeWindow, True)

            def attach(self) -> None:
                if self._attached or handle._destroyed or not handle._webview:
                    return
                host_ptr = int(self.winId())
                if host_ptr:
                    objc.attach_subview(host_ptr, handle._webview)
                    self._attached = True

            def detach(self) -> None:
                if self._attached and handle._webview:
                    objc.remove_from_superview(handle._webview)
                    self._attached = False

            def sync_frame(self) -> None:
                if self._attached and not handle._destroyed and handle._webview:
                    host_ptr = int(self.winId())
                    if host_ptr:
                        objc.fit_subview_to_host(host_ptr, handle._webview)

            def resizeEvent(self, event) -> None:
                super().resizeEvent(event)
                self.sync_frame()

            def showEvent(self, event) -> None:
                super().showEvent(event)
                if not self._attached:
                    self.attach()
                else:
                    self.sync_frame()

        self._win = _HostWin(parent)
        self._win.setWindowTitle(title)
        self._win.resize(1100, 750)
        if self.always_on_top:
            self._win.setWindowFlags(self._win.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)

        container = _WKContainer(self._win)
        self._container = container
        self._win.setCentralWidget(container)
        self._objc.load_url(self._webview, url)
        self._loaded_url = url

    def show(self) -> None:
        if self._destroyed:
            return
        if self.unload_on_hide and self._loaded_url == "about:blank":
            self._objc.load_url(self._webview, self.url)
            self._loaded_url = self.url
        self._win.show()
        self._win.raise_()
        self._win.activateWindow()
        self._container.attach()
        self._container.sync_frame()

    def hide(self) -> None:
        if self._destroyed:
            return
        if self.unload_on_hide and self._loaded_url != "about:blank":
            self._objc.stop_loading(self._webview)
            self._objc.load_url(self._webview, "about:blank")
            self._loaded_url = "about:blank"
        self._win.hide()

    def is_visible(self) -> bool:
        return not self._destroyed and self._win.isVisible()

    def navigate(self, url: str) -> None:
        self.url = url
        if not self._destroyed and self._webview:
            self._objc.load_url(self._webview, url)
            self._loaded_url = url

    def reload(self) -> None:
        if not self._destroyed and self._webview:
            self._objc.reload(self._webview)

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
            self._objc.stop_loading(self._webview)
            self._container.detach()
        except Exception:
            pass
        try:
            self._objc.release(self._webview)
        except Exception:
            pass
        self._webview = 0
        try:
            self._win.deleteLater()
        except Exception:
            pass
