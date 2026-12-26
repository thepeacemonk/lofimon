"""Live production HTML preview generator for Lofimon Settings."""

from __future__ import annotations

import html
from typing import Optional

from ..core import config, onigiri_bridge
from ..games.focumon import deck_widget as focumon_widget, stats_service as focumon_stats
from ..games.lofi_town import deck_widget as lofi_widget


def _wallpaper_css(wallpaper: Optional[dict], dark: bool) -> str:
    fallback = "#171717" if dark else "#f4f4f5"
    wp = onigiri_bridge.resolve_wallpaper_data_uri(wallpaper)
    if not isinstance(wp, dict):
        return f"background:{fallback};"
    color = wp.get("color") or fallback
    if wp.get("kind") != "image" or not wp.get("url"):
        return f"background:{color};"
    url = str(wp["url"]).replace("'", "%27")
    opacity = max(0.0, min(1.0, float(wp.get("opacity", 1.0) or 1.0)))
    blur = max(0.0, float(wp.get("blur_px", 0.0) or 0.0))
    blur_css = f"filter:blur({blur:.2f}px);" if blur > 0 else ""
    return (
        f"background-color:{color};background-image:url('{url}');"
        f"background-size:cover;background-position:center;opacity:{opacity:.3f};{blur_css}"
    )


def wrap_preview_document(
    content: str,
    css: str = "",
    *,
    dark: bool = False,
    wallpaper: Optional[dict] = None,
) -> str:
    fallback = "#171717" if dark else "#f4f4f5"
    base_color = (wallpaper.get("color") if isinstance(wallpaper, dict) else None) or fallback
    wp_css = _wallpaper_css(wallpaper, dark)
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><style>
html,body{{margin:0;width:100%;height:100%;overflow:hidden;background:{base_color};font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}}
body{{display:flex;align-items:center;justify-content:center;position:relative}}
#wp{{position:absolute;inset:-24px;{wp_css}}}
#safe{{position:absolute;inset:14px;display:flex;align-items:center;justify-content:center;overflow:hidden}}
#fit{{position:relative;display:flex;align-items:center;justify-content:center;flex:0 0 auto;transform-origin:center center}}
{css}
</style></head><body>
<div id="wp"></div><div id="safe"><div id="fit">{content}</div></div>
<script>
(function(){{
  function fit(){{
    var safe=document.getElementById('safe'),node=document.getElementById('fit');
    if(!safe||!node)return;
    node.style.transform='none';
    var r=node.getBoundingClientRect();
    var w=Math.max(node.scrollWidth,r.width,1),h=Math.max(node.scrollHeight,r.height,1);
    var s=Math.min(1,(safe.clientWidth-12)/w,(safe.clientHeight-12)/h);
    node.style.transform='scale('+Math.max(.12,s)+')';
  }}
  addEventListener('load',fit);addEventListener('resize',fit);
  setTimeout(fit,30);setTimeout(fit,150);
}})();
</script></body></html>"""


def render_preview(game: str, variant: str = "default", theme: str = "light") -> str:
    dark = theme == "dark"
    try:
        if game == "lofi_town":
            cfg = config.store.get_section("lofi_town")
            css = lofi_widget.generate_css() + onigiri_bridge.sizing_css(
                "#lofi-widget-container", "#lofi-widget", cfg, 200, 200
            )
            body = f'<div id="lofi-widget-container">{lofi_widget.generate_html()}</div>'
            return wrap_preview_document(
                body, css, dark=dark, wallpaper=onigiri_bridge.main_menu_wallpaper(dark)
            )

        if game == "focumon":
            cfg = config.store.get_section("focumon")
            username = str(cfg.get("focumon_username") or "").strip()
            sample = None
            if variant != "empty":
                sample = focumon_stats.get_cached_stats(username) if username else None
                if not sample:
                    sample = {
                        "username": username or "Trainer",
                        "trainer_level": "12",
                        "focudex_progress": "24/186",
                    }
            css = focumon_widget.generate_css(is_dark=dark) + onigiri_bridge.sizing_css(
                "#focumon-widget-container", "#focumon-widget", cfg, 200, 200
            )
            body = f'<div id="focumon-widget-container">{focumon_widget.generate_html(sample)}</div>'
            return wrap_preview_document(
                body, css, dark=dark, wallpaper=onigiri_bridge.main_menu_wallpaper(dark)
            )
    except Exception as exc:
        return wrap_preview_document(
            f"<div style='padding:18px;font-size:13px;color:#ef6461'>Preview error: {html.escape(str(exc))}</div>",
            dark=dark,
        )
    return ""
