"""Focumon module using the unified web host and async cached stats fetcher."""

from __future__ import annotations

from ...core import config
from ...web_host import get_or_create_window
from . import deck_widget, stats_service

FOCUMON_URL = "https://www.focumon.com"


def show_focumon() -> None:
    from aqt import mw

    cfg = config.store.get_section("focumon")
    general = config.store.get_section("general")
    win = get_or_create_window(
        "focumon",
        "Focumon",
        FOCUMON_URL,
        always_on_top=bool(cfg.get("always_on_top", False)),
        unload_on_hide=bool(general.get("unload_on_hide", True)),
        parent=mw,
    )
    win.show()


def show_profile() -> None:
    from aqt import mw
    from aqt.utils import showInfo
    from .stats_dialog import StatsDialog

    username = str(config.store.get_path("focumon.focumon_username", "") or "").strip()
    if not username:
        showInfo("Set your Focumon username in Lofimon Settings > Focumon first.")
        return

    cached = stats_service.get_cached_stats(username)
    if cached and len(cached) > 1:
        StatsDialog(cached, mw).exec()
        return

    def _done(data, err):
        if err:
            showInfo(err)
            return
        if data and len(data) > 1:
            StatsDialog(data, mw).exec()
        else:
            showInfo(f"No stats found for @{username}.")

    stats_service.fetch_async(username, callback=_done, force=True)


def init() -> None:
    deck_widget.init_deck_widget()
