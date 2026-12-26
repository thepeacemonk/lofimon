"""
Non-destructive one-time migration from the two legacy standalone add-ons:
- 1799253175 (Lofi.Town for Anki)
- 516325516  (Focumon for Anki)

Senchadō (585575504) remains a separate add-on and is not touched.
Never modifies or deletes any file in the legacy add-on folders.
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List

from . import config, safe_storage

LEGACY_LOFI_ID = "1799253175"
LEGACY_FOCUMON_ID = "516325516"


def _addons_dir() -> str:
    return os.path.dirname(safe_storage.addon_root())


def _read_legacy_meta_config(addon_id: str) -> Dict[str, Any]:
    meta_path = os.path.join(_addons_dir(), addon_id, "meta.json")
    if not os.path.isfile(meta_path):
        return {}
    try:
        with open(meta_path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        cfg = data.get("config") if isinstance(data, dict) else None
        return cfg if isinstance(cfg, dict) else {}
    except Exception:
        return {}


def detect_legacy_addons() -> Dict[str, bool]:
    base = _addons_dir()
    return {
        LEGACY_LOFI_ID: os.path.isdir(os.path.join(base, LEGACY_LOFI_ID)),
        LEGACY_FOCUMON_ID: os.path.isdir(os.path.join(base, LEGACY_FOCUMON_ID)),
    }


def detect_running_legacy_addons() -> List[str]:
    import sys

    running = []
    for aid in (LEGACY_LOFI_ID, LEGACY_FOCUMON_ID):
        if aid in sys.modules:
            running.append(aid)
    return running


def run_migration_if_needed(*, force: bool = False) -> List[str]:
    """Import settings from legacy lofi.town and Focumon add-ons if not yet done."""
    config.store.ensure_loaded()
    if not force and config.store.get_path("general.migrated_from_legacy", False):
        return []

    migrated: List[str] = []

    lofi_cfg = _read_legacy_meta_config(LEGACY_LOFI_ID)
    if lofi_cfg:
        allowed = (
            "always_on_top",
            "hide_widget",
            "manual_widget_width",
            "manual_widget_height",
            "show_welcome",
        )
        patch = {k: lofi_cfg[k] for k in allowed if k in lofi_cfg}
        if patch:
            config.store.update_section("lofi_town", patch, immediate=True)
            migrated.append(f"lofi.town ({LEGACY_LOFI_ID})")

    focu_cfg = _read_legacy_meta_config(LEGACY_FOCUMON_ID)
    if focu_cfg:
        allowed = (
            "always_on_top",
            "hide_deck_widget",
            "focumon_username",
            "manual_widget_width",
            "manual_widget_height",
            "show_welcome",
        )
        patch = {k: focu_cfg[k] for k in allowed if k in focu_cfg}
        if patch:
            config.store.update_section("focumon", patch, immediate=True)
            migrated.append(f"Focumon ({LEGACY_FOCUMON_ID})")

    config.store.set_path("general.migrated_from_legacy", True, immediate=True)
    if migrated:
        config.store.set_path("general.migration_sources", migrated, immediate=True)
        safe_storage.create_backup_archive("post_migration")

    return migrated
