"""Unified Onigiri-style WebUI settings dialog for Lofimon."""

from __future__ import annotations

_active_dialog = None


def open_settings(initial_page: str = "engine") -> None:
    global _active_dialog
    from aqt import mw
    from .dialog import LofimonSettingsDialog

    if _active_dialog is not None:
        try:
            _active_dialog.switch_page(initial_page)
            _active_dialog.center_on_screen()
            _active_dialog.show()
            _active_dialog.raise_()
            _active_dialog.activateWindow()
            return
        except RuntimeError:
            _active_dialog = None

    dlg = LofimonSettingsDialog(mw, initial_page=initial_page)
    _active_dialog = dlg

    def _clear(*_args) -> None:
        global _active_dialog
        if _active_dialog is dlg:
            _active_dialog = None

    dlg.finished.connect(_clear)
    dlg.exec()
