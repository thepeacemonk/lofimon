"""Themed Focumon trainer card dialog (reads cached base64 or raw sprite bytes)."""

from __future__ import annotations

import base64
import os
import time
from typing import Optional

from aqt.qt import (
    QColor,
    QDialog,
    QFont,
    QFontDatabase,
    QFontMetrics,
    QFrame,
    QHBoxLayout,
    QIcon,
    QImage,
    QLabel,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPushButton,
    QRectF,
    QSize,
    QSizePolicy,
    Qt,
    QVBoxLayout,
    QWidget,
)

try:
    from PyQt6.QtSvg import QSvgRenderer
except Exception:
    try:
        from PyQt5.QtSvg import QSvgRenderer  # type: ignore[no-redef]
    except Exception:
        QSvgRenderer = None  # type: ignore[assignment]

from ...core import onigiri_bridge

_ASSETS_DIR = os.path.join(os.path.dirname(__file__), "assets")
_CACHED_SILKSCREEN: Optional[str] = None

_LIGHT_PALETTE = {
    "bg": "#F3ECE3",
    "card": "#FFFCF8",
    "card_strip": "#F7F0E7",
    "stage_top": "#FFFDFA",
    "stage_bottom": "#F3EADF",
    "stage_dot": (117, 92, 82, 26),
    "stage_ground": (117, 92, 82, 34),
    "stage_shadow": (60, 36, 36, 32),
    "border": "#DFD1C0",
    "border_soft": "#EAE0D2",
    "fg": "#332020",
    "fg_muted": "#6E554B",
    "fg_faint": "#947C71",
    "pill_bg": "#2B2220",
    "pill_border": "#2B2220",
    "pill_fg": "#FCF5ED",
    "accent": "#FFDD19",
    "accent_edge": "#D4A600",
    "accent_hi": "#FFEE70",
    "accent_soft_bg": "#FFF3B3",
    "accent_soft_border": "#E9D164",
    "accent_soft_fg": "#664B00",
    "track_bg": "#E9DFD3",
    "track_edge": "#D9CCBC",
    "btn_primary_bg": "#2E2421",
    "btn_primary_hover": "#3F322E",
    "btn_primary_press": "#211917",
    "btn_primary_fg": "#FCF5ED",
    "btn_sec_bg": "#FFFCF8",
    "btn_sec_hover": "#EFE6DA",
    "btn_sec_press": "#E5D9C9",
    "danger": "#C94A3F",
    "emblem_bg": "#F9F9EF",
    "emblem_border": "#DFD1C0",
}

_DARK_PALETTE = {
    "bg": "#1A1412",
    "card": "#231B18",
    "card_strip": "#1D1614",
    "stage_top": "#2B221E",
    "stage_bottom": "#201815",
    "stage_dot": (252, 240, 228, 19),
    "stage_ground": (252, 240, 228, 26),
    "stage_shadow": (0, 0, 0, 96),
    "border": "#3C2F29",
    "border_soft": "#302420",
    "fg": "#FCF0E4",
    "fg_muted": "#C1AB9D",
    "fg_faint": "#8F786A",
    "pill_bg": "#342924",
    "pill_border": "#4B3B34",
    "pill_fg": "#FCF0E4",
    "accent": "#FFDD19",
    "accent_edge": "#C99E00",
    "accent_hi": "#FFF082",
    "accent_soft_bg": "#3B3114",
    "accent_soft_border": "#5E4D1B",
    "accent_soft_fg": "#FFDF3B",
    "track_bg": "#332824",
    "track_edge": "#43342E",
    "btn_primary_bg": "#FAF0E4",
    "btn_primary_hover": "#FFFFFF",
    "btn_primary_press": "#E5D7C6",
    "btn_primary_fg": "#231B18",
    "btn_sec_bg": "#2B221E",
    "btn_sec_hover": "#362A25",
    "btn_sec_press": "#42332D",
    "danger": "#F06A5F",
    "emblem_bg": "#F9F9EF",
    "emblem_border": "#4B3B34",
}


def _load_silkscreen() -> str:
    global _CACHED_SILKSCREEN
    if _CACHED_SILKSCREEN is not None:
        return _CACHED_SILKSCREEN
    font_path = os.path.join(_ASSETS_DIR, "Silkscreen-Regular.ttf")
    if os.path.isfile(font_path):
        fid = QFontDatabase.addApplicationFont(font_path)
        if fid != -1:
            fams = QFontDatabase.applicationFontFamilies(fid)
            if fams:
                _CACHED_SILKSCREEN = fams[0]
                return _CACHED_SILKSCREEN
    _CACHED_SILKSCREEN = "monospace"
    return _CACHED_SILKSCREEN


def _sprite_bytes(stats: dict, raw_key: str, b64_key: str) -> bytes | None:
    if raw_key in stats and stats[raw_key]:
        return stats[raw_key]
    if b64_key in stats and stats[b64_key]:
        try:
            return base64.b64decode(stats[b64_key])
        except Exception:
            return None
    return None


def _trim_image(raw: bytes) -> Optional[QImage]:
    """Decode PNG bytes and trim transparent margins for crisp baseline alignment."""
    img = QImage.fromData(raw)
    if img.isNull():
        return None
    img = img.convertToFormat(QImage.Format.Format_ARGB32)
    w, h = img.width(), img.height()
    min_x, min_y = w, h
    max_x, max_y = -1, -1
    for y in range(h):
        for x in range(w):
            if img.pixelColor(x, y).alpha() > 8:
                if x < min_x:
                    min_x = x
                if x > max_x:
                    max_x = x
                if y < min_y:
                    min_y = y
                if y > max_y:
                    max_y = y
    if max_x < min_x or max_y < min_y:
        return img
    return img.copy(min_x, min_y, max_x - min_x + 1, max_y - min_y + 1)


def _format_synced_age(fetched_at, *, compact: bool = False) -> str:
    try:
        ts = float(fetched_at or 0)
    except (TypeError, ValueError):
        return ""
    if ts <= 0:
        return ""
    delta = int(time.time() - ts)
    if delta < 0:
        return ""
    if delta < 60:
        return "Just now" if compact else "Synced just now"
    if delta < 3600:
        mins = delta // 60
        return f"{mins}m ago" if compact else f"Synced {mins}m ago"
    if delta < 86400:
        hrs = delta // 3600
        return f"{hrs}h ago" if compact else f"Synced {hrs}h ago"
    days = delta // 86400
    return f"{days}d ago" if compact else f"Synced {days}d ago"


def _load_emblem_pixmap(size: int = 24, dpr: float = 2.0) -> Optional[QPixmap]:
    path = os.path.join(_ASSETS_DIR, "focumon_icon.png")
    if not os.path.isfile(path):
        return None
    img = QImage(path)
    if img.isNull():
        return None
    img = img.convertToFormat(QImage.Format.Format_ARGB32)
    w, h = img.width(), img.height()
    min_x, min_y = w, h
    max_x, max_y = -1, -1
    for y in range(h):
        for x in range(w):
            c = img.pixelColor(x, y)
            if c.alpha() > 20 and not (c.red() > 235 and c.green() > 235 and c.blue() > 220):
                if x < min_x:
                    min_x = x
                if x > max_x:
                    max_x = x
                if y < min_y:
                    min_y = y
                if y > max_y:
                    max_y = y
    if max_x >= min_x and max_y >= min_y:
        img = img.copy(min_x, min_y, max_x - min_x + 1, max_y - min_y + 1)
    px = max(1, int(round(size * dpr)))
    scaled = img.scaled(
        px,
        px,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.FastTransformation,
    )
    pm = QPixmap.fromImage(scaled)
    pm.setDevicePixelRatio(dpr)
    return pm


def _render_svg_icon(filename: str, color_hex: str, size: int = 14) -> QIcon:
    if QSvgRenderer is None:
        return QIcon()
    path = os.path.join(_ASSETS_DIR, filename)
    if not os.path.isfile(path):
        return QIcon()
    try:
        with open(path, "r", encoding="utf-8") as handle:
            svg_bytes = handle.read().encode("utf-8")
    except OSError:
        return QIcon()
    renderer = QSvgRenderer(svg_bytes)
    if not renderer.isValid():
        return QIcon()
    dpr = 2.0
    px = max(1, int(round(size * dpr)))
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(painter, QRectF(0, 0, px, px))
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(pm.rect(), QColor(color_hex))
    painter.end()
    pm.setDevicePixelRatio(dpr)
    return QIcon(pm)


def _elided_label_text(widget: QLabel, text: str, max_width: int) -> str:
    fm = QFontMetrics(widget.font())
    elided = fm.elidedText(text, Qt.TextElideMode.ElideRight, max(20, max_width))
    if elided != text:
        widget.setToolTip(text)
    else:
        widget.setToolTip("")
    return elided


class _SpriteStage(QWidget):
    """Crisp integer-scaled trainer & companion stage with dot grid and grounded shadows."""

    def __init__(
        self,
        trainer_bytes: Optional[bytes],
        focumon_bytes: Optional[bytes],
        palette: dict,
        *,
        top_radius: int = 15,
        round_bottom: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._palette = palette
        self._top_radius = top_radius
        self._round_bottom = round_bottom
        self._trainer_img = _trim_image(trainer_bytes) if trainer_bytes else None
        self._focumon_img = _trim_image(focumon_bytes) if focumon_bytes else None
        self.setFixedHeight(160)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def has_sprites(self) -> bool:
        return self._trainer_img is not None or self._focumon_img is not None

    def set_sprites(self, trainer_bytes: Optional[bytes], focumon_bytes: Optional[bytes]) -> None:
        self._trainer_img = _trim_image(trainer_bytes) if trainer_bytes else None
        self._focumon_img = _trim_image(focumon_bytes) if focumon_bytes else None
        self.update()

    def _compute_scale(self, img: QImage, max_w: int, max_h: int) -> float:
        if img.width() <= 0 or img.height() <= 0:
            return 1.0
        # Prefer exact 2x nearest-neighbor scaling for crisp 56x56 pixel art.
        if img.width() * 2 <= max_w and img.height() * 2 <= max_h:
            return 2.0
        if img.width() <= max_w and img.height() <= max_h:
            return 1.0
        return min(max_w / img.width(), max_h / img.height())

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w = float(self.width())
        h = float(self.height())
        r = float(self._top_radius)

        # Clip to rounded top corners (and optionally bottom corners if no info strip below).
        clip = QPainterPath()
        if self._round_bottom:
            clip.addRoundedRect(QRectF(0, 0, w, h), r, r)
        else:
            clip.moveTo(0, h)
            clip.lineTo(0, r)
            clip.quadTo(0, 0, r, 0)
            clip.lineTo(w - r, 0)
            clip.quadTo(w, 0, w, r)
            clip.lineTo(w, h)
            clip.closeSubpath()
        p.setClipPath(clip)

        # Subtle warm vertical surface wash.
        grad = QLinearGradient(0, 0, 0, h)
        grad.setColorAt(0.0, QColor(self._palette["stage_top"]))
        grad.setColorAt(1.0, QColor(self._palette["stage_bottom"]))
        p.fillRect(QRectF(0, 0, w, h), grad)

        # Sparse retro dot-grid backdrop (kept quiet so sprites stay the hero).
        dr, dg, db, da = self._palette["stage_dot"]
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(dr, dg, db, da))
        step = 16
        for gy in range(14, int(h) - 18, step):
            for gx in range(14, int(w) - 10, step):
                p.drawRect(QRectF(gx, gy, 2, 2))

        baseline_y = h - 22.0

        # Quiet horizon line grounding the pair.
        gr, gg, gb, ga = self._palette["stage_ground"]
        p.setPen(QPen(QColor(gr, gg, gb, ga), 1.0))
        p.drawLine(int(24), int(baseline_y), int(w - 24), int(baseline_y))

        # Disable smoothing before drawing pixel art.
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        sprites: list[tuple[str, QImage]] = []
        if self._trainer_img is not None:
            sprites.append(("trainer", self._trainer_img))
        if self._focumon_img is not None:
            sprites.append(("focumon", self._focumon_img))
        if not sprites:
            p.end()
            return

        max_sprite_h = int(h - 42)
        if len(sprites) == 2:
            t_img = sprites[0][1]
            f_img = sprites[1][1]
            gap = 28.0
            avail_w = int(w - 48 - gap)
            t_scale = self._compute_scale(t_img, max(40, avail_w // 2), max_sprite_h)
            f_scale = self._compute_scale(f_img, max(40, avail_w - int(t_img.width() * t_scale)), max_sprite_h)
            # Keep both sprites matched to the tighter integer scale when both fit nicely.
            shared_scale = min(t_scale, f_scale)
            tw = t_img.width() * shared_scale
            th = t_img.height() * shared_scale
            fw = f_img.width() * shared_scale
            fh = f_img.height() * shared_scale
            total_w = tw + gap + fw
            if total_w > w - 40:
                shrink = (w - 40) / total_w
                tw *= shrink
                th *= shrink
                fw *= shrink
                fh *= shrink
                total_w = tw + gap + fw
            start_x = (w - total_w) / 2.0
            items = [
                (t_img, start_x, baseline_y - th, tw, th),
                (f_img, start_x + tw + gap, baseline_y - fh, fw, fh),
            ]
        else:
            img = sprites[0][1]
            scale = self._compute_scale(img, int(w - 64), max_sprite_h)
            sw = img.width() * scale
            sh = img.height() * scale
            items = [(img, (w - sw) / 2.0, baseline_y - sh, sw, sh)]

        # Grounded contact shadows first.
        sr, sg, sb, sa = self._palette["stage_shadow"]
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(sr, sg, sb, sa))
        for _img, x, _y, sw, _sh in items:
            shadow_w = max(32.0, sw * 0.88)
            shadow_x = x + (sw - shadow_w) / 2.0
            p.drawEllipse(QRectF(shadow_x, baseline_y - 4.0, shadow_w, 9.0))

        # Crisp integer-aligned nearest-neighbor sprites.
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        for img, x, y, sw, sh in items:
            target = QRectF(round(x), round(y), round(sw), round(sh))
            p.drawImage(target, img)
        p.end()


class _FocudexBar(QWidget):
    """Flat tactile Focudex progress bar with clean edge definition and zero inner text clipping."""

    def __init__(self, current: int, maximum: int, palette: dict, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._palette = palette
        self._maximum = max(1, maximum)
        self._current = max(0, min(current, self._maximum))
        self.setFixedHeight(12)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_progress(self, current: int, maximum: int) -> None:
        self._maximum = max(1, maximum)
        self._current = max(0, min(current, self._maximum))
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        radius = rect.height() / 2.0

        # Track
        p.setPen(QPen(QColor(self._palette["track_edge"]), 1.0))
        p.setBrush(QColor(self._palette["track_bg"]))
        p.drawRoundedRect(rect, radius, radius)

        if self._current > 0:
            ratio = self._current / self._maximum
            fill_w = max(rect.height(), rect.width() * ratio)
            fill_rect = QRectF(rect.x(), rect.y(), min(fill_w, rect.width()), rect.height())

            p.save()
            fill_path = QPainterPath()
            fill_path.addRoundedRect(fill_rect, radius, radius)
            p.setClipPath(fill_path)
            p.fillRect(fill_rect, QColor(self._palette["accent"]))
            # Crisp top highlight band for a clean pixel-handheld finish.
            p.fillRect(
                QRectF(fill_rect.x(), fill_rect.y(), fill_rect.width(), 3.0),
                QColor(self._palette["accent_hi"]),
            )
            p.restore()

            p.setPen(QPen(QColor(self._palette["accent_edge"]), 1.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(fill_rect, radius, radius)
        p.end()


class StatsDialog(QDialog):
    def __init__(self, stats_data: dict, parent=None) -> None:
        super().__init__(parent)
        self.stats_data = dict(stats_data or {})
        self._closed = False
        self._refreshing = False
        self._is_dark = bool(onigiri_bridge.effective_is_dark())
        self._palette = _DARK_PALETTE if self._is_dark else _LIGHT_PALETTE
        self._font_family = _load_silkscreen()

        self._dialog_width = 388
        self.setWindowTitle("Focumon Stats")
        self.finished.connect(self._on_finished)

        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(20, 18, 20, 18)
        self._root.setSpacing(14)

        self._apply_stylesheet()
        self._build_ui()

    def _sync_size(self) -> None:
        self._root.activate()
        w = self._dialog_width
        h = self._root.heightForWidth(w) if self._root.hasHeightForWidth() else self._root.sizeHint().height()
        if h <= 0:
            h = self.sizeHint().height()
        self.setFixedSize(w, h)

    def _on_finished(self, *_args) -> None:
        self._closed = True

    def _apply_stylesheet(self) -> None:
        p = self._palette
        ff = self._font_family
        self.setStyleSheet(f"""
            QDialog {{
                background-color: {p["bg"]};
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            }}
            QLabel {{
                color: {p["fg"]};
                background: transparent;
            }}
            QFrame#emblemBox {{
                background-color: {p["emblem_bg"]};
                border: 1px solid {p["emblem_border"]};
                border-radius: 11px;
            }}
            QLabel#eyebrow {{
                font-family: '{ff}', monospace;
                font-size: 9px;
                color: {p["fg_faint"]};
                letter-spacing: 0.4px;
            }}
            QLabel#username {{
                font-size: 17px;
                font-weight: 700;
                color: {p["fg"]};
                letter-spacing: -0.2px;
            }}
            QLabel#syncMeta {{
                font-size: 10.5px;
                font-weight: 500;
                color: {p["fg_faint"]};
            }}
            QLabel#syncMetaError {{
                font-size: 11px;
                font-weight: 500;
                color: {p["danger"]};
                padding: 0 2px;
            }}
            QPushButton#refreshBtn {{
                background-color: {p["btn_sec_bg"]};
                border: 1px solid {p["border"]};
                border-radius: 10px;
                padding: 0;
            }}
            QPushButton#refreshBtn:hover {{
                background-color: {p["btn_sec_hover"]};
                border-color: {p["fg_faint"]};
            }}
            QPushButton#refreshBtn:pressed {{
                background-color: {p["btn_sec_press"]};
            }}
            QPushButton#refreshBtn:disabled {{
                background-color: {p["card_strip"]};
                border-color: {p["border_soft"]};
            }}
            QFrame#card {{
                background-color: {p["card"]};
                border: 1px solid {p["border"]};
                border-radius: 16px;
            }}
            QFrame#cardStrip {{
                background-color: {p["card_strip"]};
                border: none;
                border-top: 1px solid {p["border_soft"]};
                border-bottom-left-radius: 15px;
                border-bottom-right-radius: 15px;
            }}
            QFrame#cardStripOnly {{
                background-color: {p["card"]};
                border: none;
                border-radius: 15px;
            }}
            QFrame#vDivider {{
                background-color: {p["border_soft"]};
                border: none;
            }}
            QLabel#cellEyebrow {{
                font-size: 9.5px;
                font-weight: 700;
                color: {p["fg_faint"]};
                letter-spacing: 0.7px;
            }}
            QLabel#companionName {{
                font-size: 13px;
                font-weight: 700;
                color: {p["fg"]};
            }}
            QLabel#levelPill {{
                font-family: '{ff}', monospace;
                font-size: 11px;
                color: {p["pill_fg"]};
                background-color: {p["pill_bg"]};
                border: 1px solid {p["pill_border"]};
                border-radius: 7px;
                padding: 4px 8px;
            }}
            QLabel#sectionTitle {{
                font-size: 12.5px;
                font-weight: 600;
                color: {p["fg"]};
            }}
            QLabel#dexCur {{
                font-size: 13px;
                font-weight: 700;
                color: {p["fg"]};
            }}
            QLabel#dexMax {{
                font-size: 12px;
                font-weight: 500;
                color: {p["fg_muted"]};
            }}
            QLabel#pctPill {{
                font-size: 10.5px;
                font-weight: 700;
                color: {p["accent_soft_fg"]};
                background-color: {p["accent_soft_bg"]};
                border: 1px solid {p["accent_soft_border"]};
                border-radius: 6px;
                padding: 2px 7px;
            }}
            QPushButton#secondaryBtn {{
                background-color: {p["btn_sec_bg"]};
                color: {p["fg"]};
                border: 1px solid {p["border"]};
                border-radius: 10px;
                padding: 8px 14px;
                font-size: 12.5px;
                font-weight: 600;
                min-height: 20px;
            }}
            QPushButton#secondaryBtn:hover {{
                background-color: {p["btn_sec_hover"]};
                border-color: {p["fg_faint"]};
            }}
            QPushButton#secondaryBtn:pressed {{
                background-color: {p["btn_sec_press"]};
            }}
            QPushButton#primaryBtn {{
                background-color: {p["btn_primary_bg"]};
                color: {p["btn_primary_fg"]};
                border: 1px solid {p["btn_primary_bg"]};
                border-radius: 10px;
                padding: 8px 22px;
                font-size: 12.5px;
                font-weight: 600;
                min-height: 20px;
            }}
            QPushButton#primaryBtn:hover {{
                background-color: {p["btn_primary_hover"]};
                border-color: {p["btn_primary_hover"]};
            }}
            QPushButton#primaryBtn:pressed {{
                background-color: {p["btn_primary_press"]};
                border-color: {p["btn_primary_press"]};
            }}
        """)

    def _clear_layout(self, layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
            elif item.layout() is not None:
                self._clear_layout(item.layout())

    def _build_ui(self, status_text: Optional[str] = None, status_error: bool = False) -> None:
        self._clear_layout(self._root)
        p = self._palette
        data = self.stats_data

        # ── Header ──────────────────────────────────────────────────────────
        header = QHBoxLayout()
        header.setContentsMargins(2, 0, 0, 0)
        header.setSpacing(11)

        emblem_pm = _load_emblem_pixmap(size=24)
        if emblem_pm is not None:
            emblem = QFrame()
            emblem.setObjectName("emblemBox")
            emblem.setFixedSize(40, 40)
            el = QHBoxLayout(emblem)
            el.setContentsMargins(0, 0, 0, 0)
            el.setAlignment(Qt.AlignmentFlag.AlignCenter)
            emblem_lbl = QLabel()
            emblem_lbl.setPixmap(emblem_pm)
            emblem_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            el.addWidget(emblem_lbl)
            header.addWidget(emblem, 0, Qt.AlignmentFlag.AlignVCenter)

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        eyebrow = QLabel("FOCUMON · TRAINER CARD")
        eyebrow.setObjectName("eyebrow")
        title_col.addWidget(eyebrow)

        username = str(data.get("username") or "").strip()
        hero_text = f"@{username}" if username else "Trainer Profile"
        user_lbl = QLabel()
        user_lbl.setObjectName("username")
        user_lbl.setText(_elided_label_text(user_lbl, hero_text, 195))
        title_col.addWidget(user_lbl)
        header.addLayout(title_col, 1)

        if username:
            meta_compact = (
                status_text
                if (status_text is not None and not status_error)
                else _format_synced_age(data.get("fetched_at"), compact=True)
            )
            if meta_compact:
                sync_lbl = QLabel(meta_compact)
                sync_lbl.setObjectName("syncMeta")
                sync_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                header.addWidget(sync_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

            refresh_btn = QPushButton()
            refresh_btn.setObjectName("refreshBtn")
            refresh_btn.setFixedSize(32, 32)
            refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            refresh_btn.setToolTip("Refresh stats from focumon.com")
            refresh_btn.setEnabled(not self._refreshing)
            icon_color = p["fg_faint"] if self._refreshing else p["fg_muted"]
            icon = _render_svg_icon("refresh.svg", icon_color, size=13)
            if not icon.isNull():
                refresh_btn.setIcon(icon)
                refresh_btn.setIconSize(QSize(13, 13))
            else:
                refresh_btn.setText("↻")
            refresh_btn.clicked.connect(self._on_refresh_clicked)
            header.addWidget(refresh_btn, 0, Qt.AlignmentFlag.AlignVCenter)
            self._refresh_btn = refresh_btn
        else:
            self._refresh_btn = None

        self._root.addLayout(header)

        if status_error and status_text:
            err_lbl = QLabel(status_text)
            err_lbl.setObjectName("syncMetaError")
            err_lbl.setWordWrap(True)
            self._root.addWidget(err_lbl)

        # ── Hero Trainer & Companion Card ───────────────────────────────────
        t_bytes = _sprite_bytes(data, "trainer_sprite_data", "trainer_sprite_b64")
        f_bytes = _sprite_bytes(data, "focumon_sprite_data", "focumon_sprite_b64")
        has_sprites = bool(t_bytes or f_bytes)
        has_trainer_lvl = "trainer_level" in data and str(data["trainer_level"]).strip() != ""
        has_focumon_lvl = "focumon_level" in data and str(data["focumon_level"]).strip() != ""
        focumon_name = str(data.get("focumon_name") or "").strip()
        has_strip = has_trainer_lvl or has_focumon_lvl or bool(focumon_name)

        if has_sprites or has_strip:
            hero_card = QFrame()
            hero_card.setObjectName("card")
            hero_lay = QVBoxLayout(hero_card)
            hero_lay.setContentsMargins(1, 1, 1, 1)
            hero_lay.setSpacing(0)

            if has_sprites:
                stage = _SpriteStage(
                    t_bytes,
                    f_bytes,
                    p,
                    top_radius=15,
                    round_bottom=not has_strip,
                )
                hero_lay.addWidget(stage)

            if has_strip:
                strip = QFrame()
                strip.setObjectName("cardStrip" if has_sprites else "cardStripOnly")
                strip_lay = QHBoxLayout(strip)
                strip_lay.setContentsMargins(12, 12, 12, 13)
                strip_lay.setSpacing(0)

                show_left = has_trainer_lvl
                show_right = has_focumon_lvl or bool(focumon_name)

                if show_left:
                    left_col = QVBoxLayout()
                    left_col.setContentsMargins(6, 0, 10, 0)
                    left_col.setSpacing(5)
                    left_eye = QLabel("TRAINER")
                    left_eye.setObjectName("cellEyebrow")
                    left_eye.setAlignment(Qt.AlignmentFlag.AlignCenter)
                    left_col.addWidget(left_eye)

                    lvl_row = QHBoxLayout()
                    lvl_row.setContentsMargins(0, 0, 0, 0)
                    lvl_row.addStretch()
                    t_pill = QLabel(f"LV.{data['trainer_level']}")
                    t_pill.setObjectName("levelPill")
                    lvl_row.addWidget(t_pill)
                    lvl_row.addStretch()
                    left_col.addLayout(lvl_row)
                    strip_lay.addLayout(left_col, 1 if not show_right else 4)

                if show_left and show_right:
                    divider = QFrame()
                    divider.setObjectName("vDivider")
                    divider.setFixedWidth(1)
                    strip_lay.addWidget(divider)

                if show_right:
                    right_col = QVBoxLayout()
                    right_col.setContentsMargins(10, 0, 6, 0)
                    right_col.setSpacing(5)
                    right_eye = QLabel("CURRENT FOCUMON")
                    right_eye.setObjectName("cellEyebrow")
                    right_eye.setAlignment(Qt.AlignmentFlag.AlignCenter)
                    right_col.addWidget(right_eye)

                    comp_row = QHBoxLayout()
                    comp_row.setContentsMargins(0, 0, 0, 0)
                    comp_row.setSpacing(7)
                    comp_row.addStretch()
                    if focumon_name:
                        name_lbl = QLabel()
                        name_lbl.setObjectName("companionName")
                        max_name_w = 132 if (show_left and has_focumon_lvl) else 220
                        name_lbl.setText(_elided_label_text(name_lbl, focumon_name, max_name_w))
                        comp_row.addWidget(name_lbl, 0, Qt.AlignmentFlag.AlignVCenter)
                    if has_focumon_lvl:
                        f_pill = QLabel(f"LV.{data['focumon_level']}")
                        f_pill.setObjectName("levelPill")
                        comp_row.addWidget(f_pill, 0, Qt.AlignmentFlag.AlignVCenter)
                    comp_row.addStretch()
                    right_col.addLayout(comp_row)
                    strip_lay.addLayout(right_col, 1 if not show_left else 6)

                hero_lay.addWidget(strip)

            self._root.addWidget(hero_card)

        # ── Focudex Progress Card ───────────────────────────────────────────
        if "focudex_progress" in data and str(data["focudex_progress"]).strip():
            raw_dex = str(data["focudex_progress"]).strip()
            dex_card = QFrame()
            dex_card.setObjectName("card")
            dex_lay = QVBoxLayout(dex_card)
            dex_lay.setContentsMargins(16, 13, 16, 15)
            dex_lay.setSpacing(10)

            top_row = QHBoxLayout()
            top_row.setSpacing(6)
            dex_title = QLabel("Focudex Progress")
            dex_title.setObjectName("sectionTitle")
            top_row.addWidget(dex_title, 0, Qt.AlignmentFlag.AlignVCenter)
            top_row.addStretch()

            parsed = None
            try:
                cur_s, max_s = raw_dex.split("/", 1)
                cur_v = max(0, int(cur_s.strip()))
                max_v = max(1, int(max_s.strip()))
                parsed = (cur_v, max_v)
            except Exception:
                parsed = None

            if parsed is not None:
                cur_v, max_v = parsed
                pct = int(round(min(1.0, cur_v / max_v) * 100))
                cur_lbl = QLabel(str(cur_v))
                cur_lbl.setObjectName("dexCur")
                max_lbl = QLabel(f"/ {max_v}")
                max_lbl.setObjectName("dexMax")
                pct_lbl = QLabel(f"{pct}%")
                pct_lbl.setObjectName("pctPill")
                count_wrap = QHBoxLayout()
                count_wrap.setSpacing(2)
                count_wrap.addWidget(cur_lbl, 0, Qt.AlignmentFlag.AlignBaseline)
                count_wrap.addWidget(max_lbl, 0, Qt.AlignmentFlag.AlignBaseline)
                top_row.addLayout(count_wrap)
                top_row.addSpacing(4)
                top_row.addWidget(pct_lbl, 0, Qt.AlignmentFlag.AlignVCenter)
                dex_lay.addLayout(top_row)
                dex_lay.addWidget(_FocudexBar(cur_v, max_v, p))
            else:
                val_lbl = QLabel(raw_dex)
                val_lbl.setObjectName("levelPill")
                top_row.addWidget(val_lbl, 0, Qt.AlignmentFlag.AlignVCenter)
                dex_lay.addLayout(top_row)

            self._root.addWidget(dex_card)

        # ── Footer ──────────────────────────────────────────────────────────
        self._root.addSpacing(2)
        footer = QHBoxLayout()
        footer.setSpacing(10)

        open_btn = QPushButton("Open Focumon")
        open_btn.setObjectName("secondaryBtn")
        open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        pad_icon = _render_svg_icon("gamepad.svg", p["fg_muted"], size=13)
        if not pad_icon.isNull():
            open_btn.setIcon(pad_icon)
            open_btn.setIconSize(QSize(13, 13))
        open_btn.clicked.connect(self._on_open_focumon)
        footer.addWidget(open_btn)

        footer.addStretch()

        close_btn = QPushButton("Close")
        close_btn.setObjectName("primaryBtn")
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setDefault(True)
        close_btn.clicked.connect(self.accept)
        footer.addWidget(close_btn)

        self._root.addLayout(footer)
        self._sync_size()

    def _on_open_focumon(self) -> None:
        try:
            from . import show_focumon

            show_focumon()
        except Exception:
            return

    def _on_refresh_clicked(self) -> None:
        if self._refreshing:
            return
        username = str(self.stats_data.get("username") or "").strip()
        if not username:
            return
        try:
            from . import deck_widget, stats_service
        except Exception:
            return

        self._refreshing = True
        self._build_ui(status_text="Syncing…", status_error=False)

        def _done(data, err) -> None:
            if self._closed:
                return
            self._refreshing = False
            if err:
                self._build_ui(status_text=str(err), status_error=True)
                return
            if data and len(data) > 1:
                self.stats_data = dict(data)
                try:
                    deck_widget.reset_cache()
                    from aqt import mw

                    if getattr(mw, "state", "") == "deckBrowser":
                        mw.deckBrowser.refresh()
                except Exception:
                    pass
                self._build_ui(status_text="Just now", status_error=False)
            else:
                self._build_ui(status_text=f"No stats found for @{username}.", status_error=True)

        started = stats_service.fetch_async(username, callback=_done, force=True)
        if not started:
            self._refreshing = False
            self._build_ui(status_text="Syncing…", status_error=False)
