"""Non-blocking, Onigiri-compatible deck browser widget for Focumon."""

from __future__ import annotations

import html
import os
from typing import Optional

from ...core import assets, config, onigiri_bridge
from . import stats_service

_ASSETS_DIR = os.path.join(os.path.dirname(__file__), "assets")
_cached_html: Optional[str] = None
_hooks_registered = False


def generate_css(is_dark: Optional[bool] = None) -> str:
    if is_dark is None:
        is_dark = onigiri_bridge.effective_is_dark()
    bg_color = "#242424" if is_dark else "#FAF8F2"
    text_color = "#FAF8F2" if is_dark else "#242424"
    stat_bg = "#202020" if is_dark else "#E3E2DC"
    font_face = assets.font_face_css(os.path.join(_ASSETS_DIR, "Silkscreen-Regular.ttf"), "Silkscreen")
    return f"""
        {font_face}
        #focumon-widget-container {{
            position: relative;
            display: inline-block;
            margin-top: 20px;
            margin-bottom: 20px;
            margin-left: 6.875px;
            margin-right: 6.875px;
        }}
        #focumon-widget {{
            width: 200px;
            height: 200px;
            border-radius: 20px;
            background: {bg_color};
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            padding: 12px;
            box-sizing: border-box;
            color: {text_color};
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            overflow: hidden;
            position: relative;
        }}
        #focumon-widget .widget-username {{
            font-size: 12px;
            font-weight: 700;
            margin-bottom: 4px;
            text-align: center;
            font-family: 'Silkscreen', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        }}
        #focumon-widget .sprites-container {{
            position: relative;
            width: 140px;
            height: 65px;
            margin-bottom: 6px;
            display: flex;
            align-items: center;
            justify-content: center;
        }}
        #focumon-widget .sprite {{
            position: absolute;
            width: 60px;
            height: 60px;
            object-fit: contain;
            image-rendering: pixelated;
            bottom: 1px;
        }}
        #focumon-widget .sprite.trainer {{ left: 21px; z-index: 2; }}
        #focumon-widget .sprite.focumon {{ left: 59px; z-index: 1; }}
        #focumon-widget .widget-content {{
            display: flex;
            flex-direction: column;
            align-items: center;
            gap: 4px;
            width: 100%;
            margin-top: 2px;
        }}
        #focumon-widget .stat-row {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            font-size: 10px;
            background: {stat_bg};
            padding: 8px 10px;
            border-radius: 16px;
            width: 90%;
            line-height: 1;
            box-sizing: border-box;
        }}
        #focumon-widget .stat-label {{
            font-weight: 600;
            font-family: 'Silkscreen', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            color: {text_color};
        }}
        #focumon-widget .stat-value {{
            display: inline-flex;
            align-items: center;
            justify-content: center;
            font-weight: normal;
            font-family: 'Silkscreen', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, monospace;
            font-size: 8px;
            line-height: 1;
            color: #D1D0D0;
            background: #2E282A;
            padding: 4px 6px;
            border-radius: 8px;
        }}
        #focumon-widget .no-stats {{
            font-size: 11px;
            text-align: center;
            opacity: 0.9;
            line-height: 1.4;
            margin-top: 6px;
            font-family: 'Silkscreen', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        }}
        #focumon-widget .top-buttons {{
            position: absolute;
            top: 10px;
            right: 10px;
            display: flex;
            flex-direction: column;
            gap: 6px;
            z-index: 10;
        }}
        #focumon-widget .icon-btn {{
            width: 16px;
            height: 16px;
            cursor: pointer;
            opacity: 0.45;
            transition: opacity 0.2s ease;
            color: {text_color};
            display: flex;
            align-items: center;
            justify-content: center;
        }}
        #focumon-widget .icon-btn:hover {{ opacity: 1; }}
        #focumon-widget .icon-btn svg {{ width: 100%; height: 100%; fill: currentColor; }}
    """


def generate_html(stats_data: Optional[dict] = None) -> str:
    gear_svg = assets.read_text_cached(os.path.join(_ASSETS_DIR, "gear.svg"))
    refresh_svg = assets.read_text_cached(os.path.join(_ASSETS_DIR, "refresh.svg"))
    gamepad_svg = assets.read_text_cached(os.path.join(_ASSETS_DIR, "gamepad.svg"))
    buttons_html = f"""
        <div class="top-buttons">
            <div class="icon-btn" onclick="pycmd('focumon_settings')" title="Settings">{gear_svg}</div>
            <div class="icon-btn" onclick="pycmd('focumon_refresh')" title="Refresh">{refresh_svg}</div>
            <div class="icon-btn" onclick="pycmd('focumon_open')" title="Open Focumon">{gamepad_svg}</div>
        </div>
    """
    if not stats_data or len(stats_data) <= 1:
        fam_uri = assets.image_data_uri(os.path.join(_ASSETS_DIR, "focumon_fam.png"))
        img_html = (
            f'<img src="{fam_uri}" style="width: 45%; height: auto; margin-bottom: 0px; border-radius: 8px;" alt="Focumon">'
            if fam_uri
            else ""
        )
        return f"""
            <div id="focumon-widget">
                {buttons_html}
                {img_html}
                <div class="no-stats">Pair your username<br>in Settings<br>using the gear icon</div>
            </div>
        """

    username = html.escape(str(stats_data.get("username", "Trainer")))
    parts = [buttons_html, f'<div class="widget-username">{username}</div>']

    t_b64 = stats_data.get("trainer_sprite_b64")
    f_b64 = stats_data.get("focumon_sprite_b64")
    if t_b64 or f_b64:
        parts.append('<div class="sprites-container">')
        if t_b64:
            parts.append(f'<img class="sprite trainer" src="data:image/png;base64,{t_b64}" alt="Trainer">')
        if f_b64:
            parts.append(f'<img class="sprite focumon" src="data:image/png;base64,{f_b64}" alt="Focumon">')
        parts.append("</div>")

    parts.append('<div class="widget-content">')
    if "trainer_level" in stats_data:
        lvl = html.escape(str(stats_data["trainer_level"]))
        parts.append(
            f'<div class="stat-row"><span class="stat-label">Level</span>'
            f'<span class="stat-value">LV.{lvl}</span></div>'
        )
    if "focudex_progress" in stats_data:
        dex = html.escape(str(stats_data["focudex_progress"]))
        parts.append(
            f'<div class="stat-row"><span class="stat-label">Focudex</span>'
            f'<span class="stat-value">{dex}</span></div>'
        )
    parts.append("</div>")
    return f'<div id="focumon-widget">{"".join(parts)}</div>'


def reset_cache(*_args, **_kwargs) -> None:
    global _cached_html
    _cached_html = None


def _on_bg_fetch_done(data, _err) -> None:
    if not data:
        return
    reset_cache()
    try:
        from aqt import mw

        if getattr(mw, "state", "") == "deckBrowser":
            mw.deckBrowser.refresh()
    except Exception:
        pass


def _handle_commands(handled, message, _context):
    if message == "focumon_settings":
        from ...settings_ui import open_settings

        open_settings("focumon")
        return (True, None)
    if message == "focumon_open":
        from . import show_focumon

        show_focumon()
        return (True, None)
    if message == "focumon_refresh":
        username = str(config.store.get_path("focumon.focumon_username", "") or "").strip()
        if username:
            stats_service.fetch_async(username, callback=_on_bg_fetch_done, force=True)
        reset_cache()
        try:
            from aqt import mw
            from ...web_host import _LIVE_WINDOWS

            if "focumon" in _LIVE_WINDOWS:
                _LIVE_WINDOWS["focumon"].reload()
            if getattr(mw, "state", "") == "deckBrowser":
                mw.deckBrowser.refresh()
        except Exception:
            pass
        return (True, None)
    return handled


def _render_widget(_deck_browser, content) -> None:
    global _cached_html
    cfg = config.store.get_section("focumon")
    if not cfg.get("enabled", True) or cfg.get("hide_deck_widget", False):
        return
    if "id='focumon-widget-container'" in content.stats or 'id="focumon-widget-container"' in content.stats:
        return
    username = str(cfg.get("focumon_username", "") or "").strip()
    if username and stats_service.is_cache_stale(username):
        # Always non-blocking: render cached/placeholder immediately, refresh in background.
        stats_service.fetch_async(username, callback=_on_bg_fetch_done, force=False)
    if _cached_html is None:
        cached_stats = stats_service.get_cached_stats(username) if username else None
        css = generate_css() + onigiri_bridge.sizing_css(
            "#focumon-widget-container", "#focumon-widget", cfg, 200, 200
        )
        _cached_html = (
            f"<div id='focumon-widget-container'><style>{css}</style>"
            f"{generate_html(cached_stats)}</div>"
        )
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
