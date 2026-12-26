"""LRU-cached asset loader (base64 data URIs, SVGs, images) matching Onigiri's bounds."""

from __future__ import annotations

import base64
import os
import threading
from collections import OrderedDict
from typing import Optional

_LOCK = threading.RLock()
_URI_CACHE: "OrderedDict[tuple, str]" = OrderedDict()
_TEXT_CACHE: "OrderedDict[tuple, str]" = OrderedDict()
_MAX_ENTRIES = 64
_MAX_BYTES = 16 * 1024 * 1024
_MAX_ITEM_BYTES = 4 * 1024 * 1024
_CACHE_BYTES = 0

_MIME_MAP = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
    ".ttf": "font/ttf",
    ".woff2": "font/woff2",
}


def clear_caches() -> None:
    global _CACHE_BYTES
    with _LOCK:
        _URI_CACHE.clear()
        _TEXT_CACHE.clear()
        _CACHE_BYTES = 0


def read_text_cached(path: str) -> str:
    if not path or not os.path.isfile(path):
        return ""
    try:
        st = os.stat(path)
        key = (os.path.abspath(path), st.st_mtime_ns, st.st_size)
        with _LOCK:
            cached = _TEXT_CACHE.get(key)
            if cached is not None:
                _TEXT_CACHE.move_to_end(key)
                return cached
        with open(path, "r", encoding="utf-8") as handle:
            content = handle.read()
        with _LOCK:
            _TEXT_CACHE[key] = content
            while len(_TEXT_CACHE) > _MAX_ENTRIES:
                _TEXT_CACHE.popitem(last=False)
        return content
    except OSError:
        return ""


def image_base64_cached(path: str) -> str:
    """Return raw base64 payload for a local image file."""
    uri = image_data_uri(path)
    if not uri:
        return ""
    _, _, payload = uri.partition(",")
    return payload


def image_data_uri(path: str) -> str:
    global _CACHE_BYTES
    if not path or not os.path.isfile(path):
        return ""
    ext = os.path.splitext(path)[1].lower()
    mime = _MIME_MAP.get(ext)
    if not mime:
        return ""
    try:
        st = os.stat(path)
        key = (os.path.abspath(path), st.st_mtime_ns, st.st_size)
        with _LOCK:
            cached = _URI_CACHE.get(key)
            if cached is not None:
                _URI_CACHE.move_to_end(key)
                return cached
        with open(path, "rb") as handle:
            encoded = base64.b64encode(handle.read()).decode("ascii")
        uri = f"data:{mime};base64,{encoded}"
        size = len(uri)
        if size <= _MAX_ITEM_BYTES:
            with _LOCK:
                while _URI_CACHE and (
                    len(_URI_CACHE) >= _MAX_ENTRIES
                    or _CACHE_BYTES + size > _MAX_BYTES
                ):
                    _, evicted = _URI_CACHE.popitem(last=False)
                    _CACHE_BYTES = max(0, _CACHE_BYTES - len(evicted))
                _URI_CACHE[key] = uri
                _CACHE_BYTES += size
        return uri
    except OSError:
        return ""


def font_face_css(ttf_path: str, family: str) -> str:
    uri = image_data_uri(ttf_path)
    if not uri:
        return ""
    return (
        f"@font-face {{\n"
        f"  font-family: '{family}';\n"
        f"  src: url('{uri}') format('truetype');\n"
        f"  font-weight: normal;\n"
        f"  font-style: normal;\n"
        f"  font-display: swap;\n"
        f"}}"
    )
