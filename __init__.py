"""
Lofimon — unified add-on combining:
- lofi.town (1799253175)
- Focumon   (516325516)

Features:
- Onigiri-patterned WebUI Settings with auto-save & live previews
- Onigiri-grade crash-safe storage (atomic writes, .bak, snapshots, external mirror)
- Cross-platform lightweight rendering engine:
    macOS   : Dormer (v2 C ABI, optional) -> Native WKWebView (ctypes) -> QWebEngineView
    Windows : Edge WebView2 (pywebview / app shell) -> QWebEngineView
    Linux   : WebKitGTK (isolated GTK subprocess) -> QWebEngineView
- 100% compatible with Onigiri (1011095603) and Bento Widgets menu
"""

from __future__ import annotations

from aqt import gui_hooks, mw

from . import web_host
from .core import config, migration, onigiri_bridge, safe_storage
from .games import focumon, lofi_town
from .settings_ui import open_settings

_HOOKS_REGISTERED = False


def _refresh_lofimon() -> None:
    lofi_town.reload_lofi()
    focumon.deck_widget.reset_cache()
    try:
        if getattr(mw, "state", "") == "deckBrowser":
            mw.deckBrowser.refresh()
    except Exception:
        pass


def _register_game_widgets() -> None:
    running_legacy = set(migration.detect_running_legacy_addons())

    if migration.LEGACY_LOFI_ID not in running_legacy:
        onigiri_bridge.register_game_widget(
            migration.LEGACY_LOFI_ID,
            "lofi.town",
            settings_callback=lambda: open_settings("lofi_town"),
            open_callback=lofi_town.show_lofi,
            hook_id="Lofimon.games.lofi_town",
            color="#9EAC32",
        )
    if migration.LEGACY_FOCUMON_ID not in running_legacy:
        onigiri_bridge.register_game_widget(
            migration.LEGACY_FOCUMON_ID,
            "Focumon",
            settings_callback=lambda: open_settings("focumon"),
            open_callback=focumon.show_focumon,
            hook_id="Lofimon.games.focumon",
            color="#F2B705",
        )


def _register_onigiri_integration(*, allow_menu_fallback: bool = True) -> None:
    _register_game_widgets()
    onigiri_bridge.mount_menu(
        "Lofimon",
        [
            ("Open lofi.town", lofi_town.show_lofi),
            ("Open Focumon", focumon.show_focumon),
            ("Focumon Profile", focumon.show_profile),
            ("-", lambda: None),
            ("Lofimon Settings", lambda: open_settings("engine")),
            ("Refresh Lofimon", _refresh_lofimon),
        ],
        allow_fallback=allow_menu_fallback,
    )


def _on_main_window_did_init() -> None:
    from aqt.qt import QTimer

    # Register widgets and attach to Onigiri immediately if it is already up.
    _register_onigiri_integration(allow_menu_fallback=False)
    # After all main_window_did_init hooks run, fall back to the top-level
    # menubar only if Onigiri did not expose a menu.
    QTimer.singleShot(0, lambda: _register_onigiri_integration(allow_menu_fallback=True))


def _on_profile_did_open() -> None:
    config.store.load()
    migrated = migration.run_migration_if_needed()
    if migrated:
        print(f"[Lofimon] Migrated legacy data: {', '.join(migrated)}")
    notices = safe_storage.take_notices()
    if notices:
        try:
            from aqt.utils import tooltip

            tooltip("Lofimon: " + notices[0], period=4500)
        except Exception:
            pass
    _register_onigiri_integration(allow_menu_fallback=True)


def _on_sync_will_start() -> None:
    config.store.flush()


def _on_profile_will_close() -> None:
    config.store.flush()
    web_host.destroy_all_windows()


def _init() -> None:
    global _HOOKS_REGISTERED
    if _HOOKS_REGISTERED:
        return
    _HOOKS_REGISTERED = True

    gui_hooks.main_window_did_init.append(_on_main_window_did_init)
    gui_hooks.profile_did_open.append(_on_profile_did_open)
    gui_hooks.sync_will_start.append(_on_sync_will_start)
    gui_hooks.profile_will_close.append(_on_profile_will_close)

    # Guard against duplicating widgets if a standalone legacy add-on is still active.
    running_legacy = set(migration.detect_running_legacy_addons())
    if migration.LEGACY_LOFI_ID not in running_legacy:
        lofi_town.init()
    if migration.LEGACY_FOCUMON_ID not in running_legacy:
        focumon.init()

    _register_game_widgets()


_init()
