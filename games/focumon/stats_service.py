"""
Non-blocking Focumon stats fetcher with persistent JSON + sprite cache.

Fixes the legacy add-on's biggest performance bug: calling ``urllib.urlopen``
synchronously on the Qt main thread every time the deck browser rendered.
"""

from __future__ import annotations

import base64
import threading
import time
import urllib.error
import urllib.request
from typing import Callable, Dict, Optional

from ...core import config
from . import scrapers

_IN_FLIGHT = False
_LOCK = threading.Lock()


def _download_bytes(url: str, timeout: int = 5) -> Optional[bytes]:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
    except Exception:
        return None


def fetch_sync(username: str) -> tuple[Optional[Dict], Optional[str]]:
    username = str(username or "").strip()
    if not username:
        return None, "Missing Focumon username."
    url = f"https://www.focumon.com/trainers/{username}"
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"},
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            html_doc = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None, f"Profile not found for @{username}."
        return None, f"HTTP Error {exc.code}: {exc.reason}"
    except urllib.error.URLError as exc:
        return None, f"Network error: {exc.reason}"
    except Exception as exc:
        return None, f"Error fetching stats: {exc}"

    data: Dict = {"username": username, "fetched_at": time.time()}
    levels = scrapers.extract_levels(html_doc)
    if levels:
        data.update(levels)
    focudex = scrapers.extract_focudex(html_doc)
    if focudex:
        data["focudex_progress"] = focudex
    focumon_name = scrapers.extract_focumon_name(html_doc)
    if focumon_name:
        data["focumon_name"] = focumon_name
    sprites = scrapers.extract_sprite_urls(html_doc)
    if sprites:
        if "trainer_sprite" in sprites:
            raw = _download_bytes(f"https://www.focumon.com{sprites['trainer_sprite']}")
            if raw:
                data["trainer_sprite_b64"] = base64.b64encode(raw).decode("ascii")
        if "focumon_sprite" in sprites:
            raw = _download_bytes(f"https://www.focumon.com{sprites['focumon_sprite']}")
            if raw:
                data["focumon_sprite_b64"] = base64.b64encode(raw).decode("ascii")

    if len(data) <= 2:
        return None, f"No stats found for @{username}."
    return data, None


def get_cached_stats(username: str) -> Optional[Dict]:
    username = str(username or "").strip().lower()
    if not username:
        return None
    cache = config.store.get_focumon_cache()
    if str(cache.get("username") or "").strip().lower() == username and len(cache) > 2:
        return cache
    return None


def is_cache_stale(username: str) -> bool:
    cached = get_cached_stats(username)
    if not cached:
        return True
    ttl_min = max(1, int(config.store.get_path("focumon.cache_ttl_minutes", 15) or 15))
    return (time.time() - float(cached.get("fetched_at", 0) or 0)) > (ttl_min * 60)


def fetch_async(
    username: str,
    *,
    callback: Optional[Callable[[Optional[Dict], Optional[str]], None]] = None,
    force: bool = False,
) -> bool:
    """Start a background stats refresh. Returns True if a request was launched."""
    global _IN_FLIGHT
    username = str(username or "").strip()
    if not username:
        return False
    if not force and not is_cache_stale(username):
        return False

    with _LOCK:
        if _IN_FLIGHT:
            return False
        _IN_FLIGHT = True

    def _dispatch(data: Optional[Dict], err: Optional[str]) -> None:
        global _IN_FLIGHT
        try:
            if data:
                config.store.set_focumon_cache(data)
            if callback:
                callback(data, err)
        finally:
            with _LOCK:
                _IN_FLIGHT = False

    def _worker() -> None:
        data, err = fetch_sync(username)
        try:
            from aqt import mw

            if mw is not None and getattr(mw, "taskman", None) is not None:
                mw.taskman.run_on_main(lambda: _dispatch(data, err))
                return
        except Exception:
            pass
        _dispatch(data, err)

    threading.Thread(target=_worker, daemon=True, name="Lofimon-FocumonFetch").start()
    return True
