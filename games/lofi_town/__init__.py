"""lofi.town module using the unified cross-platform lightweight web host."""

from __future__ import annotations

from ...core import config
from ...web_host import get_or_create_window
from . import deck_widget

LOFI_URL = "https://app.lofi.town/"


def show_lofi() -> None:
    from aqt import mw

    cfg = config.store.get_section("lofi_town")
    general = config.store.get_section("general")
    win = get_or_create_window(
        "lofi_town",
        "lofi.town",
        LOFI_URL,
        always_on_top=bool(cfg.get("always_on_top", False)),
        unload_on_hide=bool(cfg.get("unload_on_hide", general.get("unload_on_hide", True))),
        parent=mw,
    )
    win.show()


def reload_lofi() -> None:
    from ...web_host import _LIVE_WINDOWS

    win = _LIVE_WINDOWS.get("lofi_town")
    if win is not None:
        win.reload()
    deck_widget.reset_cache()
    try:
        from aqt import mw

        if getattr(mw, "state", "") == "deckBrowser":
            mw.deckBrowser.refresh()
    except Exception:
        pass


def init() -> None:
    deck_widget.init_deck_widget()
