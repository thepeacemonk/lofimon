"""Cached, Onigiri-compatible deck browser widget for lofi.town."""

from __future__ import annotations

import os
from typing import Optional

from ...core import assets, config, onigiri_bridge

_ASSETS_DIR = os.path.join(os.path.dirname(__file__), "assets")
_cached_html: Optional[str] = None
_hooks_registered = False


def generate_css() -> str:
    bg_color = "#DCE597"
    button_color = "#8B9556"
    button_hover_color = "#372411"
    return f"""
        #lofi-widget-container {{
            position: relative;
            display: inline-block;
            margin-top: 20px;
            margin-bottom: 20px;
            margin-left: 6.875px;
            margin-right: 6.875px;
        }}
        #lofi-widget {{
            width: 200px;
            height: 200px;
            border-radius: 25px;
            background: {bg_color};
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            padding: 15px;
            box-sizing: border-box;
            position: relative;
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        }}
        #lofi-widget .top-buttons {{
            position: absolute;
            top: 10px;
            right: 10px;
            display: flex;
            flex-direction: column;
            gap: 0px;
            z-index: 10;
        }}
        #lofi-widget .icon-btn {{
            width: 28px;
            height: 24px;
            cursor: pointer;
            background-color: transparent;
            display: flex;
            align-items: center;
            justify-content: center;
            padding: 2px;
        }}
        #lofi-widget .icon-btn svg {{
            width: 20px;
            height: 20px;
            fill: {button_color};
            transition: fill 0.3s;
        }}
        #lofi-widget .icon-btn:hover svg {{
            fill: {button_hover_color};
        }}
        #lofi-widget .main-image {{
            width: 100px;
            height: 100px;
            object-fit: contain;
            margin-bottom: 15px;
        }}
        #lofi-widget .action-btn {{
            background-color: {button_color};
            color: white;
            border: none;
            border-radius: 20px;
            padding: 10px 20px;
            font-size: 14px;
            font-weight: bold;
            cursor: pointer;
            transition: background-color 0.3s, color 0.3s;
        }}
        #lofi-widget .action-btn:hover {{
            background-color: white;
            color: {button_color};
        }}
    """


def generate_html() -> str:
    gear_svg = assets.read_text_cached(os.path.join(_ASSETS_DIR, "gear.svg"))
    refresh_svg = assets.read_text_cached(os.path.join(_ASSETS_DIR, "refresh.svg"))
    carrot_svg = assets.read_text_cached(os.path.join(_ASSETS_DIR, "carrot.svg"))
    img_uri = assets.image_data_uri(os.path.join(_ASSETS_DIR, "bunny_lofi_town.png"))
    img_html = f'<img class="main-image" src="{img_uri}" alt="Lofi Town Bunny">' if img_uri else ""

    return f"""
        <div id="lofi-widget">
            <div class="top-buttons">
                <div class="icon-btn" onclick="pycmd('lofi:settings')" title="Settings">{gear_svg}</div>
                <div class="icon-btn" onclick="pycmd('lofi:refresh')" title="Refresh">{refresh_svg}</div>
                <div class="icon-btn" onclick="pycmd('lofi:main')" title="Open Web App">{carrot_svg}</div>
            </div>
            {img_html}
            <button class="action-btn" onclick="pycmd('lofi:open')">Open lofi.town</button>
        </div>
    """


def reset_cache(*_args, **_kwargs) -> None:
    global _cached_html
    _cached_html = None


def _handle_commands(handled, message, _context):
    if message == "lofi:settings":
        from ...settings_ui import open_settings

        open_settings("lofi_town")
        return (True, None)
    if message in ("lofi:open", "lofi:main"):
        from . import show_lofi

        show_lofi()
        return (True, None)
    if message == "lofi:refresh":
        from . import reload_lofi

        reload_lofi()
        return (True, None)
    return handled


def _render_widget(_deck_browser, content) -> None:
    global _cached_html
    cfg = config.store.get_section("lofi_town")
    if not cfg.get("enabled", True) or cfg.get("hide_widget", False):
        return
    if "id='lofi-widget-container'" in content.stats or 'id="lofi-widget-container"' in content.stats:
        return
    if _cached_html is None:
        css = generate_css() + onigiri_bridge.sizing_css(
            "#lofi-widget-container", "#lofi-widget", cfg, 200, 200
        )
        _cached_html = f"<div id='lofi-widget-container'><style>{css}</style>{generate_html()}</div>"
    content.stats += _cached_html


def _on_theme_change() -> None:
    from aqt import mw

    reset_cache()
    if getattr(mw, "state", "") == "deckBrowser":
        mw.deckBrowser.refresh()


def init_deck_widget() -> None:
    global _hooks_registered
    if _hooks_registered:
        return
    from aqt import gui_hooks

    gui_hooks.deck_browser_will_render_content.append(_render_widget)
    gui_hooks.theme_did_change.append(_on_theme_change)
    gui_hooks.webview_did_receive_js_message.append(_handle_commands)
    _hooks_registered = True
