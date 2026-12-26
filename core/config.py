"""
Unified per-profile configuration and state store for Lofimon.

All runtime data lives in ``user_files/`` and persists through ``safe_storage``:
- ``settings_<profile>.json``       : general, lofi_town, focumon config
- ``focumon_cache_<profile>.json``  : cached Focumon stats + sprite data URIs
"""

from __future__ import annotations

import copy
import os
import re
import threading
from typing import Any, Dict, Optional

from . import safe_storage

_LOCK = threading.RLock()

DEFAULTS: Dict[str, Any] = {
    "general": {
        "engine_preference": "auto",  # auto | dormer | native | qt_webengine
        "dormer_path": "",
        "unload_on_hide": True,
        "migrated_from_legacy": False,
        "migration_sources": [],
    },
    "lofi_town": {
        "enabled": True,
        "always_on_top": False,
        "hide_widget": False,
        "manual_widget_width": 200,
        "manual_widget_height": 200,
        "show_welcome": False,
        "unload_on_hide": True,
    },
    "focumon": {
        "enabled": True,
        "always_on_top": False,
        "hide_deck_widget": False,
        "focumon_username": "",
        "manual_widget_width": 200,
        "manual_widget_height": 200,
        "show_welcome": False,
        "cache_ttl_minutes": 15,
    },
}


def deep_merge(base: dict, overlay: dict) -> dict:
    out = copy.deepcopy(base if isinstance(base, dict) else {})
    for key, value in (overlay or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def _safe_profile_name(raw: Optional[str] = None) -> str:
    if raw is None:
        try:
            from aqt import mw

            raw = getattr(getattr(mw, "pm", None), "name", None)
        except Exception:
            raw = None
    name = str(raw or "default").strip() or "default"
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", name)


class LofimonStore:
    """Thread-safe unified configuration and cache store bound to the active profile."""

    def __init__(self) -> None:
        self._profile: str = "default"
        self._config: Dict[str, Any] = copy.deepcopy(DEFAULTS)
        self._focumon_cache: Dict[str, Any] = {}
        self._loaded: bool = False

    @property
    def profile(self) -> str:
        return self._profile

    def settings_path(self, profile: Optional[str] = None) -> str:
        p = _safe_profile_name(profile or self._profile)
        return os.path.join(safe_storage.user_files_dir(), f"settings_{p}.json")

    def focumon_cache_path(self, profile: Optional[str] = None) -> str:
        p = _safe_profile_name(profile or self._profile)
        return os.path.join(safe_storage.user_files_dir(), f"focumon_cache_{p}.json")

    def load(self, profile: Optional[str] = None) -> None:
        with _LOCK:
            self._profile = _safe_profile_name(profile)
            raw_conf = safe_storage.read_json(
                self.settings_path(),
                default=DEFAULTS,
                label=f"Lofimon settings ({self._profile})",
            )
            cleaned = {}
            if isinstance(raw_conf, dict):
                cleaned = {k: v for k, v in raw_conf.items() if k in DEFAULTS}
            self._config = deep_merge(DEFAULTS, cleaned)

            raw_cache = safe_storage.read_json(
                self.focumon_cache_path(),
                default={},
                label="Focumon stats cache",
            )
            self._focumon_cache = raw_cache if isinstance(raw_cache, dict) else {}
            self._loaded = True

    def ensure_loaded(self) -> None:
        if not self._loaded:
            self.load()

    def get_all(self) -> Dict[str, Any]:
        with _LOCK:
            self.ensure_loaded()
            return copy.deepcopy(self._config)

    def get_section(self, section: str) -> Dict[str, Any]:
        with _LOCK:
            self.ensure_loaded()
            return copy.deepcopy(self._config.get(section, {}))

    def get_path(self, path: str, default: Any = None) -> Any:
        with _LOCK:
            self.ensure_loaded()
            node: Any = self._config
            for part in str(path).split("."):
                if not isinstance(node, dict) or part not in node:
                    return copy.deepcopy(default)
                node = node[part]
            return copy.deepcopy(node)

    def set_path(self, path: str, value: Any, *, immediate: bool = False) -> None:
        with _LOCK:
            self.ensure_loaded()
            parts = str(path).split(".")
            target = self._config
            for part in parts[:-1]:
                nxt = target.get(part)
                if not isinstance(nxt, dict):
                    nxt = {}
                    target[part] = nxt
                target = nxt
            target[parts[-1]] = copy.deepcopy(value)
            self.save(immediate=immediate)

    def update_section(self, section: str, values: Dict[str, Any], *, immediate: bool = False) -> None:
        with _LOCK:
            self.ensure_loaded()
            current = self._config.get(section, {})
            self._config[section] = deep_merge(current, values)
            self.save(immediate=immediate)

    def save(self, *, immediate: bool = False) -> bool:
        with _LOCK:
            self.ensure_loaded()
            if immediate:
                return safe_storage.atomic_write_json(self.settings_path(), self._config)
            return safe_storage.schedule_write_json(self.settings_path(), self._config)

    def reset_defaults(self) -> None:
        with _LOCK:
            migrated = self._config.get("general", {}).get("migrated_from_legacy", False)
            sources = self._config.get("general", {}).get("migration_sources", [])
            self._config = copy.deepcopy(DEFAULTS)
            self._config["general"]["migrated_from_legacy"] = migrated
            self._config["general"]["migration_sources"] = sources
            self.save(immediate=True)

    # ── Focumon cache helpers ────────────────────────────────────────────────
    def get_focumon_cache(self) -> Dict[str, Any]:
        with _LOCK:
            self.ensure_loaded()
            return copy.deepcopy(self._focumon_cache)

    def set_focumon_cache(self, payload: Dict[str, Any]) -> None:
        with _LOCK:
            self.ensure_loaded()
            self._focumon_cache = copy.deepcopy(payload)
            safe_storage.schedule_write_json(self.focumon_cache_path(), self._focumon_cache, delay_ms=800)

    def flush(self) -> None:
        safe_storage.flush_pending()
        safe_storage.mirror_all()


store = LofimonStore()
