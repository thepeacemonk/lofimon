"""Onigiri-patterned unified WebUI settings dialog for Lofimon (PyQt6 + AnkiWebView)."""

from __future__ import annotations

import json
import os
import urllib.parse
from typing import Any, Dict

from aqt import mw
from aqt.qt import QColor, QCursor, QDialog, QFileDialog, QGuiApplication, QTimer, QVBoxLayout
from aqt.webview import AnkiWebView

from .. import web_host
from ..core import assets, config, migration, onigiri_bridge, safe_storage
from ..games.focumon import deck_widget as focumon_widget, stats_service as focumon_stats
from ..games.lofi_town import deck_widget as lofi_widget
from . import previews

BRIDGE_PREFIX = "ags:"
DONATE_URL = "https://buymeacoffee.com/peacemonk"
_WEB_DIR = os.path.join(os.path.dirname(__file__), "web")


def _safe_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


def _palette(dark: bool) -> Dict[str, str]:
    """Onigiri-inspired two-island neutral chrome palette for Lofimon Settings."""
    if dark:
        return {
            "outer": "#141416",
            "panel": "#1f1f22",
            "surface": "#1f1f22",
            "surface_alt": "#26262a",
            "inset": "#2a2a2f",
            "inset_hover": "#333339",
            "hairline": "#323238",
            "hairline_soft": "#28282e",
            "fg": "#f4f4f5",
            "fg_muted": "#a1a1aa",
            "fg_faint": "#8a8a93",
            "shadow": "rgba(0,0,0,.36)",
            "danger": "#f87171",
            "accent": "#e0764e",
        }
    return {
        "outer": "#f2f2f1",
        "panel": "#ffffff",
        "surface": "#ffffff",
        "surface_alt": "#f7f7f6",
        "inset": "#f2f2f1",
        "inset_hover": "#e7e7e6",
        "hairline": "#e4e4e7",
        "hairline_soft": "#ececef",
        "fg": "#18181b",
        "fg_muted": "#5c5c66",
        "fg_faint": "#6e6e77",
        "shadow": "rgba(18,48,52,.06)",
        "danger": "#dc2626",
        "accent": "#c95d36",
    }


def _read_web_file(name: str) -> str:
    path = os.path.join(_WEB_DIR, name)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return handle.read()
    except OSError:
        return ""


class LofimonSettingsDialog(QDialog):
    def __init__(self, parent=None, *, initial_page: str = "engine") -> None:
        super().__init__(parent or mw)
        self.initial_page = initial_page or "engine"
        self.preview_theme = "dark" if onigiri_bridge.effective_is_dark() else "light"
        self.preview_variants = {
            "lofi_town": "default",
            "focumon": "paired",
        }
        self._closed = False
        self._close_requested = False
        self._centered_once = False

        self.setWindowTitle("Lofimon Settings")
        self._apply_size()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.web = AnkiWebView(self)
        layout.addWidget(self.web, 1)
        try:
            self.web.page().setBackgroundColor(QColor(_palette(onigiri_bridge.effective_is_dark())["outer"]))
        except Exception:
            pass

        self.web.set_bridge_command(self._on_bridge, self)
        self.web.stdHtml(self._render_html())
        self.finished.connect(self._cleanup)

    def _target_screen(self):
        parent = self.parentWidget() or mw
        try:
            if parent is not None and hasattr(parent, "screen"):
                scr = parent.screen()
                if scr is not None:
                    return scr
        except Exception:
            pass
        try:
            scr = QGuiApplication.screenAt(QCursor.pos())
            if scr is not None:
                return scr
        except Exception:
            pass
        try:
            scr = self.screen() if hasattr(self, "screen") else None
            if scr is not None:
                return scr
        except Exception:
            pass
        try:
            return QGuiApplication.primaryScreen()
        except Exception:
            return None

    def center_on_screen(self) -> None:
        screen = self._target_screen()
        if screen is None:
            return
        avail = screen.availableGeometry()
        frame = self.frameGeometry()
        frame.moveCenter(avail.center())
        x = max(avail.x(), min(frame.x(), avail.x() + avail.width() - frame.width()))
        y = max(avail.y(), min(frame.y(), avail.y() + avail.height() - frame.height()))
        self.move(x, y)

    def _apply_size(self) -> None:
        screen = self._target_screen()
        if screen is None:
            self.resize(980, 660)
            self.setMinimumSize(820, 520)
            return
        avail = screen.availableGeometry()
        w = min(1000, avail.width())
        h = min(max(620, int(avail.height() * 0.76)), avail.height())
        self.setMinimumSize(min(820, avail.width()), min(520, avail.height()))
        self.resize(w, h)
        self.center_on_screen()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if not self._centered_once:
            self._centered_once = True
            self.center_on_screen()
            # Re-center once the OS/window manager attaches native frame bounds.
            QTimer.singleShot(0, lambda: (not self._closed) and self.center_on_screen())

    def _build_context(self) -> dict:
        is_dark = onigiri_bridge.effective_is_dark()
        onigiri_info = onigiri_bridge.get_onigiri_info()
        addons_root = safe_storage.addon_root()

        return {
            "initialPage": self.initial_page,
            "palette": _palette(is_dark),
            "isDark": is_dark,
            "previewTheme": self.preview_theme,
            "previewVariants": self.preview_variants,
            "config": config.store.get_all(),
            "platform": web_host.platform_summary(),
            "backups": safe_storage.backup_stats(),
            "onigiri": {
                "connected": onigiri_info is not None,
                "version": str((onigiri_info or {}).get("version") or ""),
            },
            "legacy": {
                "installed": migration.detect_legacy_addons(),
                "running": migration.detect_running_legacy_addons(),
            },
            "logos": {
                "lofimon": assets.image_data_uri(
                    os.path.join(addons_root, "assets", "lofimon_icon.png")
                ),
                "lofi_town": assets.image_data_uri(
                    os.path.join(addons_root, "games", "lofi_town", "assets", "lofi_town_icon.png")
                ),
                "focumon": assets.image_data_uri(
                    os.path.join(addons_root, "games", "focumon", "assets", "focumon_icon.png")
                ),
            },
            "previews": {
                "lofi_town": previews.render_preview("lofi_town", "default", self.preview_theme),
                "focumon": previews.render_preview(
                    "focumon", self.preview_variants["focumon"], self.preview_theme
                ),
            },
            "storagePaths": {
                "settings": config.store.settings_path(),
                "focumon_cache": config.store.focumon_cache_path(),
            },
        }

    def _render_html(self) -> str:
        tpl = _read_web_file("settings.html")
        css = _read_web_file("settings.css")
        js = _read_web_file("settings.js")
        ctx = self._build_context()
        return (
            tpl.replace("/*__AGS_BOOT_BG__*/", ctx["palette"]["outer"])
            .replace("/*__AGS_CSS__*/", css)
            .replace("/*__AGS_CONTEXT__*/null", _safe_json(ctx))
            .replace("/*__AGS_JS__*/", js)
        )

    def switch_page(self, page_id: str) -> None:
        self.initial_page = page_id
        try:
            self.web.eval(f"window.AGS_SWITCH_PAGE && window.AGS_SWITCH_PAGE({json.dumps(page_id)});")
        except Exception:
            pass

    def _refresh_deck_browser(self) -> None:
        lofi_widget.reset_cache()
        focumon_widget.reset_cache()
        if getattr(mw, "state", "") == "deckBrowser":
            try:
                mw.deckBrowser.refresh()
            except Exception:
                pass

    def _apply_patch(self, patch: dict) -> dict:
        if not isinstance(patch, dict):
            return {"ok": False, "error": "Invalid patch"}
        for path, value in patch.items():
            if not isinstance(path, str) or "." not in path:
                continue
            config.store.set_path(path, value, immediate=False)

        self._refresh_deck_browser()

        out: dict = {"ok": True}
        if any(k.startswith("lofi_town.") for k in patch):
            out["preview_lofi_town"] = previews.render_preview("lofi_town", "default", self.preview_theme)
        if any(k.startswith("focumon.") for k in patch):
            out["preview_focumon"] = previews.render_preview(
                "focumon", self.preview_variants["focumon"], self.preview_theme
            )
        if any(k.startswith("general.") for k in patch):
            out["platform"] = web_host.platform_summary()
        return out

    def _handle_action(self, action: str, arg: str = "") -> dict:
        if action == "open_lofi":
            from ..games.lofi_town import show_lofi

            QTimer.singleShot(0, show_lofi)
            return {"ok": True}
        if action == "open_focumon":
            from ..games.focumon import show_focumon

            QTimer.singleShot(0, show_focumon)
            return {"ok": True}
        if action == "focumon_profile":
            from ..games.focumon import show_profile

            QTimer.singleShot(0, show_profile)
            return {"ok": True}
        if action == "focumon_sync":
            username = str(config.store.get_path("focumon.focumon_username", "") or "").strip()
            if not username:
                return {"ok": False, "error": "Enter your Focumon username first."}
            data, err = focumon_stats.fetch_sync(username)
            if err:
                return {"ok": False, "error": err}
            if data:
                config.store.set_focumon_cache(data)
                focumon_widget.reset_cache()
                self._refresh_deck_browser()
            return {
                "ok": True,
                "message": f"Synced @{username}",
                "preview_focumon": previews.render_preview(
                    "focumon", self.preview_variants["focumon"], self.preview_theme
                ),
            }
        if action == "browse_dormer":
            picked, _ = QFileDialog.getOpenFileName(
                self, "Select libdormer.dylib", "", "Dynamic Library (*.dylib);;All Files (*)"
            )
            if not picked:
                return {"ok": True, "cancelled": True}
            config.store.set_path("general.dormer_path", picked, immediate=True)
            return {
                "ok": True,
                "dormer_path": picked,
                "platform": web_host.platform_summary(),
            }
        if action == "clear_cache":
            removed = web_host.clear_all_caches()
            assets.clear_caches()
            lofi_widget.reset_cache()
            focumon_widget.reset_cache()
            return {"ok": True, "message": f"Cleared {removed} browser cache folder(s)."}
        if action == "backup_now":
            config.store.flush()
            archive = safe_storage.create_backup_archive("manual")
            return {
                "ok": bool(archive),
                "message": f"Backup saved: {os.path.basename(archive)}" if archive else "Backup failed.",
                "backups": safe_storage.backup_stats(),
            }
        if action == "restore_mirror":
            count = safe_storage.restore_from_mirror()
            config.store.load()
            self._refresh_deck_browser()
            return {
                "ok": True,
                "message": f"Restored {count} missing file(s) from external mirror.",
                "config": config.store.get_all(),
            }
        if action == "rerun_migration":
            items = migration.run_migration_if_needed(force=True)
            self._refresh_deck_browser()
            return {
                "ok": True,
                "message": (
                    "Imported: " + ", ".join(items)
                    if items
                    else "No legacy data found to import."
                ),
                "config": config.store.get_all(),
                "backups": safe_storage.backup_stats(),
            }
        if action == "open_donate":
            try:
                from aqt.utils import openLink

                openLink(DONATE_URL)
            except Exception:
                import webbrowser

                webbrowser.open(DONATE_URL)
            return {"ok": True}
        if action == "reset_defaults":
            config.store.reset_defaults()
            self._refresh_deck_browser()
            return {
                "ok": True,
                "config": config.store.get_all(),
                "platform": web_host.platform_summary(),
                "previews": {
                    "lofi_town": previews.render_preview("lofi_town", "default", self.preview_theme),
                    "focumon": previews.render_preview("focumon", self.preview_variants["focumon"], self.preview_theme),
                },
            }
        return {"ok": False, "error": f"Unknown action: {action}"}

    def _on_bridge(self, cmd: str):
        cmd = str(cmd or "")
        if not cmd.startswith(BRIDGE_PREFIX):
            return None
        action, _, raw_arg = cmd[len(BRIDGE_PREFIX) :].partition(":")
        arg = urllib.parse.unquote(raw_arg)
        if action == "ready":
            return {"ok": True}
        if action == "patch":
            try:
                patch = json.loads(arg)
            except Exception:
                return {"ok": False, "error": "Invalid JSON patch"}
            return self._apply_patch(patch)
        if action == "preview":
            try:
                payload = json.loads(arg)
                game = str(payload.get("game") or "")
                variant = str(payload.get("variant") or self.preview_variants.get(game, "default"))
                theme = str(payload.get("theme") or self.preview_theme)
                self.preview_theme = theme
                if game in self.preview_variants:
                    self.preview_variants[game] = variant
                return {"ok": True, "html": previews.render_preview(game, variant, theme)}
            except Exception as exc:
                return {"ok": False, "error": str(exc)}
        if action == "action":
            sub, _, sub_arg = arg.partition(":")
            try:
                return self._handle_action(sub, sub_arg)
            except Exception as exc:
                return {"ok": False, "error": str(exc)}
        if action == "done":
            config.store.flush()
            if not self._close_requested:
                self._close_requested = True
                QTimer.singleShot(0, self.accept)
            return {"ok": True}
        return {"ok": False, "error": f"Unknown command: {action}"}

    def _cleanup(self, *_args) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            config.store.flush()
        except Exception:
            pass
        try:
            self.web.cleanup()
        except Exception:
            pass
        self.deleteLater()
