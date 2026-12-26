"""
Compatibility bridge for Onigiri (1011095603) and the shared Bento Widgets menu.

Registers the two legacy game IDs (1799253175, 516325516) inside
``mw.bento_widgets`` whenever the standalone add-on is not already loaded, so
Onigiri's Games page and Widget Grid discover both games with zero edits
to Onigiri itself.
"""

from __future__ import annotations

import importlib
import json
import os
import sys
from typing import Callable, Iterable, Optional, Tuple

ONIGIRI_ADDON_ID = "1011095603"
ONIGIRI_MENU_OBJECT = "onigiriMenu"
LOFIMON_MENU_OBJECT = "lofimonMenu"
BENTO_MENU_OBJECT = "bentoWidgetsMenu"
WIDTH_KEY = "manual_widget_width"
HEIGHT_KEY = "manual_widget_height"


def _mw():
    from aqt import mw

    return mw


def _col_get(key: str, default=None):
    mw = _mw()
    col = getattr(mw, "col", None) if mw else None
    if col is None:
        return default
    try:
        val = col.get_config(key)
        return default if val is None else val
    except Exception:
        try:
            return col.conf.get(key, default)
        except Exception:
            return default


def _manifest_version(addon_id: str) -> str:
    mw = _mw()
    if mw is None or getattr(mw, "addonManager", None) is None:
        return ""
    path = os.path.join(mw.addonManager.addonsFolder(), addon_id, "manifest.json")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return str(json.load(handle).get("version") or "")
    except Exception:
        return ""


def get_onigiri_info() -> Optional[dict]:
    mw = _mw()
    if mw is None:
        return None
    api = getattr(mw, "onigiri_api", None)
    if isinstance(api, dict) and api.get("id") == ONIGIRI_ADDON_ID:
        return api
    for module_name, module in list(sys.modules.items()):
        if module_name == ONIGIRI_ADDON_ID or module_name.startswith(f"{ONIGIRI_ADDON_ID}."):
            module_api = getattr(module, "ONIGIRI_API", None)
            if isinstance(module_api, dict):
                return module_api
            return {
                "id": ONIGIRI_ADDON_ID,
                "version": _manifest_version(ONIGIRI_ADDON_ID),
                "status": "module-loaded",
            }
    try:
        if mw.addonManager.addonName(ONIGIRI_ADDON_ID):
            return {
                "id": ONIGIRI_ADDON_ID,
                "version": _manifest_version(ONIGIRI_ADDON_ID),
                "status": "installed",
            }
    except Exception:
        pass
    return None


def is_onigiri_detected() -> bool:
    return get_onigiri_info() is not None


def _onigiri_own_config() -> Optional[dict]:
    if not is_onigiri_detected():
        return None
    try:
        cfg_mod = importlib.import_module(f"{ONIGIRI_ADDON_ID}.core.config")
        if hasattr(cfg_mod, "get_config_readonly"):
            data = cfg_mod.get_config_readonly()
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    try:
        mw = _mw()
        data = mw.addonManager.getConfig(ONIGIRI_ADDON_ID)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return None


def effective_is_dark() -> bool:
    if is_onigiri_detected():
        try:
            cfg_mod = importlib.import_module(f"{ONIGIRI_ADDON_ID}.core.config")
            if hasattr(cfg_mod, "effective_night_mode"):
                return bool(cfg_mod.effective_night_mode())
        except Exception:
            pass
        own = _onigiri_own_config()
        if isinstance(own, dict):
            mode = str(own.get("onigiriThemeMode", "system")).lower()
            if mode in {"dark", "night", "night_mode"}:
                return True
            if mode in {"light", "day", "day_mode"}:
                return False
    try:
        from aqt.theme import theme_manager

        return bool(theme_manager.night_mode)
    except Exception:
        mw = _mw()
        return bool(getattr(getattr(mw, "pm", None), "night_mode", lambda: False)())


def onigiri_widget_radius(default: int = 20) -> int:
    info = get_onigiri_info()
    getter = info.get("get_widget_radius") if isinstance(info, dict) else None
    if callable(getter):
        try:
            return max(0, min(60, int(getter(default))))
        except Exception:
            pass
    if info:
        try:
            val = _col_get("onigiri_canvas_inset_border_radius", default)
            return max(0, min(60, int(default if val in (None, "") else val)))
        except Exception:
            pass
    return default


def manual_size(config: Optional[dict], default_width: int = 200, default_height: int = 200) -> Tuple[int, int]:
    if is_onigiri_detected():
        return (int(default_width), int(default_height))
    config = config or {}
    return (
        int(config.get(WIDTH_KEY, default_width) or default_width),
        int(config.get(HEIGHT_KEY, default_height) or default_height),
    )


def sizing_css(
    wrapper_selector: str,
    widget_selector: str,
    config: Optional[dict],
    default_width: int = 200,
    default_height: int = 200,
) -> str:
    width, height = manual_size(config, default_width, default_height)
    radius = onigiri_widget_radius()
    radius_value = f"var(--onigiri-box-effect-radius, {radius}px)"
    base_radius_css = f"border-radius: {radius_value};" if is_onigiri_detected() else ""
    widget_base = ""
    external_widget = ""
    if widget_selector != wrapper_selector:
        widget_base = f"""
        {widget_selector} {{
            width: 100%;
            height: 100%;
            max-width: 100%;
            max-height: 100%;
            margin: 0;
            box-sizing: border-box;
            {base_radius_css}
        }}
        """
        external_widget = f"""
        .external-widget-container {widget_selector} {{
            width: 100% !important;
            height: 100% !important;
            max-width: none !important;
            max-height: none !important;
            min-width: 0 !important;
            min-height: 0 !important;
            margin: 0 !important;
            flex: 1 1 auto !important;
            border-radius: inherit !important;
        }}
        """
    return f"""
        {wrapper_selector} {{
            width: {width}px;
            height: {height}px;
            max-width: 100%;
            box-sizing: border-box;
            {base_radius_css}
        }}
        {widget_base}
        .external-widget-container {wrapper_selector} {{
            width: 100% !important;
            height: 100% !important;
            min-width: 0 !important;
            min-height: 0 !important;
            margin: 0 !important;
            display: flex !important;
            border-radius: {radius_value} !important;
            overflow: hidden !important;
        }}
        {external_widget}
    """


def _theme_mode_is_separate(raw_mode, default: bool = True) -> bool:
    if raw_mode is None:
        return default
    if isinstance(raw_mode, str):
        norm = raw_mode.strip().lower()
        if norm in {"single", "shared", "linked", "false", "off", "0"}:
            return False
        if norm in {"separate", "dynamic", "true", "on", "1"}:
            return True
    return bool(raw_mode)


def _valid_image_filename(value) -> str:
    text = str(value or "").strip()
    if not text or text.startswith("#"):
        return ""
    return os.path.basename(text)


def main_menu_wallpaper(is_dark: bool) -> Optional[dict]:
    if not is_onigiri_detected():
        return None
    own = _onigiri_own_config() or {}
    colors = own.get("colors", {}) if isinstance(own, dict) else {}
    theme_key = "dark" if is_dark else "light"
    default_light = (colors.get("light") or {}).get("--bg", "#ffffff") if isinstance(colors, dict) else "#ffffff"
    default_dark = (colors.get("dark") or {}).get("--bg", "#171717") if isinstance(colors, dict) else "#171717"
    light_color = _col_get("modern_menu_bg_color_light", default_light) or default_light
    dark_color = _col_get("modern_menu_bg_color_dark", default_dark) or default_dark
    color_sep = _theme_mode_is_separate(_col_get("modern_menu_bg_color_theme_mode", "separate"), True)
    color = (dark_color if is_dark else light_color) if color_sep else light_color
    mode = _col_get("modern_menu_background_mode", "image_color") or "image_color"
    if mode == "accent":
        accent = (colors.get(theme_key) or {}).get("--accent-color", "#33AEBF") if isinstance(colors, dict) else "#33AEBF"
        return {"kind": "color", "color": accent}
    filename = ""
    if mode == "slideshow":
        images = _col_get("modern_menu_slideshow_images", []) or []
        filename = _valid_image_filename(images[0]) if images else ""
    elif mode in ("image", "image_color"):
        raw_img_mode = _col_get("modern_menu_bg_image_theme_mode", None)
        if raw_img_mode is None:
            raw_img_mode = _col_get("modern_menu_background_image_mode", "separate")
        img_sep = _theme_mode_is_separate(raw_img_mode, True)
        shared = _valid_image_filename(_col_get("modern_menu_background_image", ""))
        cur = _valid_image_filename(_col_get(f"modern_menu_background_image_{'dark' if is_dark else 'light'}", ""))
        other = _valid_image_filename(_col_get(f"modern_menu_background_image_{'light' if is_dark else 'dark'}", ""))
        filename = (cur or shared) if img_sep else (shared or cur or other)
    if not filename or mode == "color":
        return {"kind": "color", "color": color}
    blur_raw = _col_get("modern_menu_background_blur", 0)
    opacity_raw = _col_get("modern_menu_background_opacity", 100)
    return {
        "kind": "image",
        "url": f"/_addons/{ONIGIRI_ADDON_ID}/user_files/main_bg/{filename}",
        "color": color,
        "blur_px": float(0 if blur_raw is None else blur_raw) * 0.2,
        "opacity": float(100 if opacity_raw is None else opacity_raw) / 100.0,
    }


def reviewer_wallpaper(is_dark: bool) -> Optional[dict]:
    if not is_onigiri_detected():
        return None
    own = _onigiri_own_config() or {}
    mode = own.get("onigiri_reviewer_bg_mode") or _col_get("onigiri_reviewer_bg_mode", "main") or "main"
    if mode == "main":
        return main_menu_wallpaper(is_dark)
    colors = own.get("colors", {}) if isinstance(own, dict) else {}
    default_light = (colors.get("light") or {}).get("--bg", "#f2f2f2") if isinstance(colors, dict) else "#f2f2f2"
    default_dark = (colors.get("dark") or {}).get("--bg", "#2C2C2C") if isinstance(colors, dict) else "#2C2C2C"
    light_color = own.get("onigiri_reviewer_bg_light_color", default_light) or default_light
    dark_color = own.get("onigiri_reviewer_bg_dark_color", default_dark) or default_dark
    color_sep = _theme_mode_is_separate(own.get("onigiri_reviewer_bg_color_theme_mode", "separate"), True)
    color = (dark_color if is_dark else light_color) if color_sep else light_color
    filename = ""
    if mode == "slideshow":
        images = own.get("onigiri_reviewer_slideshow_images", []) or []
        filename = _valid_image_filename(images[0]) if images else ""
    elif mode in ("image", "image_color"):
        raw_img_mode = own.get("onigiri_reviewer_bg_image_theme_mode", None)
        if raw_img_mode is None:
            raw_img_mode = own.get("onigiri_reviewer_bg_image_mode", "separate")
        img_sep = _theme_mode_is_separate(raw_img_mode, True)
        shared = _valid_image_filename(own.get("onigiri_reviewer_bg_image", ""))
        cur = _valid_image_filename(own.get(f"onigiri_reviewer_bg_image_{'dark' if is_dark else 'light'}", ""))
        other = _valid_image_filename(own.get(f"onigiri_reviewer_bg_image_{'light' if is_dark else 'dark'}", ""))
        filename = (cur or shared) if img_sep else (shared or cur or other)
    if not filename or mode == "color":
        return {"kind": "color", "color": color}
    blur_raw = own.get("onigiri_reviewer_bg_blur", 0)
    opacity_raw = own.get("onigiri_reviewer_bg_opacity", 100)
    return {
        "kind": "image",
        "url": f"/_addons/{ONIGIRI_ADDON_ID}/user_files/reviewer_bg/{filename}",
        "color": color,
        "blur_px": float(0 if blur_raw is None else blur_raw) * 0.2,
        "opacity": float(100 if opacity_raw is None else opacity_raw) / 100.0,
    }


def resolve_wallpaper_data_uri(wallpaper: Optional[dict]) -> Optional[dict]:
    """Convert Onigiri /_addons/... URLs into local data URIs for srcdoc previews."""
    if not isinstance(wallpaper, dict) or wallpaper.get("kind") != "image":
        return wallpaper
    from . import assets

    raw_url = str(wallpaper.get("url") or "")
    prefix = "/_addons/"
    if raw_url.startswith(prefix):
        import urllib.parse

        rel = urllib.parse.unquote(raw_url[len(prefix) :].split("?", 1)[0])
        addons_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        candidate = os.path.normpath(os.path.join(addons_root, rel))
        if candidate.startswith(addons_root) and os.path.isfile(candidate):
            uri = assets.image_data_uri(candidate)
            if uri:
                out = dict(wallpaper)
                out["url"] = uri
                return out
    return wallpaper


def _menubar():
    mw = _mw()
    return getattr(getattr(mw, "form", None), "menubar", None) if mw else None


def _find_onigiri_menu():
    mw = _mw()
    if mw is None:
        return None
    api = getattr(mw, "onigiri_api", None)
    if isinstance(api, dict) and callable(api.get("get_onigiri_menu")):
        try:
            menu = api["get_onigiri_menu"]()
            if menu is not None:
                return menu
        except Exception:
            pass
    menu = getattr(mw, "onigiri_menu", None)
    if menu is not None:
        return menu
    menubar = _menubar()
    if menubar is None:
        return None
    for action in menubar.actions():
        candidate = action.menu()
        if candidate and candidate.objectName() == ONIGIRI_MENU_OBJECT:
            return candidate
    return None


def _find_standalone_menu():
    menubar = _menubar()
    if menubar is None:
        return None
    for action in menubar.actions():
        candidate = action.menu()
        if candidate and candidate.objectName() == LOFIMON_MENU_OBJECT:
            return candidate
    return None


def _remove_standalone_menu() -> None:
    menubar = _menubar()
    if menubar is None:
        return
    menu = _find_standalone_menu()
    if menu is not None:
        menubar.removeAction(menu.menuAction())


def _find_bento_menu():
    menubar = _menubar()
    if menubar is None:
        return None
    for action in menubar.actions():
        menu = action.menu()
        if menu and menu.objectName() == BENTO_MENU_OBJECT:
            return menu
    return None


def _remove_legacy_bento_submenu(marker: str = "Lofimon:submenu") -> None:
    menubar = _menubar()
    menu = _find_bento_menu()
    if menu is None:
        return
    removed = False
    for action in list(menu.actions()):
        submenu = action.menu()
        if submenu and submenu.property("bento_marker") == marker:
            menu.removeAction(action)
            removed = True
    if not removed:
        return
    while menu.actions() and menu.actions()[-1].isSeparator():
        menu.removeAction(menu.actions()[-1])
    remaining = [a for a in menu.actions() if not a.isSeparator()]
    if menubar is not None and (
        not remaining
        or (len(remaining) == 1 and remaining[0].property("bento_marker") == "onigiri-settings")
    ):
        menubar.removeAction(menu.menuAction())


def get_bento_menu():
    from aqt.qt import QMenu

    mw = _mw()
    menu = _find_bento_menu()
    if menu is None:
        menu = QMenu("Bento Widgets", mw)
        menu.setObjectName(BENTO_MENU_OBJECT)
        mw.form.menubar.addMenu(menu)
    _ensure_onigiri_shortcut(menu)
    return menu


def _open_onigiri_settings() -> None:
    mw = _mw()
    api = getattr(mw, "onigiri_api", None)
    opener = api.get("open_settings") if isinstance(api, dict) else None
    if callable(opener):
        opener()
        return
    for module_name in (f"{ONIGIRI_ADDON_ID}.api.bento",):
        try:
            importlib.import_module(module_name).open_settings(0)
            return
        except Exception:
            continue


def open_onigiri_game_page() -> None:
    """Open Onigiri Settings directly on the Lofimon (bento_games) page."""
    mw = _mw()
    api = getattr(mw, "onigiri_api", None)
    opener = api.get("open_gamification_settings") if isinstance(api, dict) else None
    if callable(opener):
        opener("bento_games")
        return
    _open_onigiri_settings()


def _ensure_onigiri_shortcut(menu) -> None:
    from aqt.qt import QAction

    if not is_onigiri_detected():
        return
    if any(action.property("bento_marker") == "onigiri-settings" for action in menu.actions()):
        return
    mw = _mw()
    if menu.actions():
        menu.addSeparator()
    action = QAction("Onigiri Settings", mw)
    action.setProperty("bento_marker", "onigiri-settings")
    action.triggered.connect(_open_onigiri_settings)
    menu.addAction(action)


def _populate_menu(menu, actions: Iterable[Tuple[str, Callable]]) -> None:
    from aqt.qt import QAction

    mw = _mw()
    menu.clear()
    for label, callback in actions:
        if label == "-":
            menu.addSeparator()
            continue
        action = QAction(label, mw)
        action.triggered.connect(lambda _checked=False, cb=callback: cb())
        menu.addAction(action)


def mount_menu(
    title: str,
    actions: Iterable[Tuple[str, Callable]],
    *,
    marker: str = "Lofimon:submenu",
    allow_fallback: bool = True,
):
    """Place Lofimon's menu inside Onigiri's dropdown, or on the menubar.

    When Onigiri is present and exposes ``register_menu_submenu`` (or its
    ``onigiriMenu`` QMenu), Lofimon mounts as a submenu inside Onigiri.
    Otherwise, when ``allow_fallback`` is True, Lofimon creates its own
    top-level menu directly on ``mw.form.menubar``.
    """
    from aqt.qt import QMenu

    mw = _mw()
    if mw is None:
        return None
    action_list = list(actions)
    _remove_legacy_bento_submenu(marker)

    # 1. Preferred path: Onigiri's official submenu bridge API.
    api = getattr(mw, "onigiri_api", None)
    register_fn = api.get("register_menu_submenu") if isinstance(api, dict) else None
    if callable(register_fn):
        try:
            submenu = register_fn(title, action_list, marker=marker, before_settings=True)
            _remove_standalone_menu()
            return submenu
        except Exception:
            pass

    # 2. Compatibility path: older Onigiri build with onigiriMenu but no API helper.
    onigiri_menu = _find_onigiri_menu()
    if onigiri_menu is not None:
        submenu = None
        for action in onigiri_menu.actions():
            candidate = action.menu()
            if candidate and candidate.property("onigiri_marker") == marker:
                submenu = candidate
                submenu.setTitle(title)
                break
        if submenu is None:
            submenu = QMenu(title, mw)
            submenu.setProperty("onigiri_marker", marker)
            before_action = next(
                (a for a in onigiri_menu.actions() if a.text().strip() == "Onigiri Settings"),
                None,
            )
            if before_action is not None:
                onigiri_menu.insertMenu(before_action, submenu)
            else:
                onigiri_menu.addMenu(submenu)
        _populate_menu(submenu, action_list)
        _remove_standalone_menu()
        return submenu

    # 3. Standalone fallback: place Lofimon directly on Anki's menubar.
    if not allow_fallback:
        return None
    menubar = _menubar()
    if menubar is None:
        return None
    menu = _find_standalone_menu()
    if menu is None:
        menu = QMenu(title, mw)
        menu.setObjectName(LOFIMON_MENU_OBJECT)
        menubar.addMenu(menu)
    else:
        menu.setTitle(title)
    _populate_menu(menu, action_list)
    return menu


def add_submenu(title: str, actions: Iterable[Tuple[str, Callable]], marker: str = "Lofimon:submenu"):
    return mount_menu(title, actions, marker=marker, allow_fallback=True)


def register_game_widget(
    legacy_id: str,
    name: str,
    *,
    settings_callback: Optional[Callable] = None,
    open_callback: Optional[Callable] = None,
    hook_id: Optional[str] = None,
    color: Optional[str] = None,
) -> None:
    """Register under a legacy Bento Game ID so Onigiri auto-discovers it."""
    mw = _mw()
    if not hasattr(mw, "bento_widgets") or not isinstance(mw.bento_widgets, dict):
        mw.bento_widgets = {}
    existing = mw.bento_widgets.get(legacy_id)
    if isinstance(existing, dict) and existing.get("provider") not in (None, "Lofimon"):
        # Standalone legacy add-on is also loaded and owns this slot.
        return
    mw.bento_widgets[legacy_id] = {
        "id": legacy_id,
        "addon_id": "Lofimon",
        "pkg": "Lofimon",
        "provider": "Lofimon",
        "hook_id": hook_id or legacy_id,
        "name": name,
        "kind": "game",
        "color": color,
        "settings_callback": settings_callback,
        "open_callback": open_callback,
        "onigiri_detected": is_onigiri_detected(),
    }
