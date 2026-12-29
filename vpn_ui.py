"""
Theme-bound PyQt6 UI widgets for VPN mode in zapret++.
Strictly follows the clean 2-panel minimalist aesthetic of the Utils tab:
- VpnConfigPanel     : Happ-style collapsible subscription & server list (Connect tab)
- VpnSettingsPage    : 2-panel Core/Network + Fragmentation & Ping (Settings tab)
- VpnTunnelPage      : 2-panel Routing Modes + App list with Add first (Tunnel tab)
- ManualImportDialog : Multiline import for URL / URI / Xray JSON / Base64
- InboundsDialog     : Local SOCKS5 / HTTP inbound configuration
- ProcessPickerDialog: Running process picker with search & icons

IMPORTANT: Never style bare `QFrame` or `QWidget` in Qt stylesheets because
`QLabel` inherits from `QFrame`! Always scope container styles by `#objectName`.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import psutil
from PyQt6.QtCore import QByteArray, QFileInfo, QPoint, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import (
    QAction,
    QColor,
    QCursor,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFileIconProvider,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from vpn_service import RustTunnelManager


# ══════════════════════════════════════════════════════════════════
#  COLOR & SVG ICON HELPERS
# ══════════════════════════════════════════════════════════════════

def _hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = (h or "#0a0a0a").lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except Exception:
        return 10, 10, 10


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02x}{:02x}{:02x}".format(
        max(0, min(255, int(rgb[0]))),
        max(0, min(255, int(rgb[1]))),
        max(0, min(255, int(rgb[2]))),
    )


def _blend(c1: str, c2: str, factor: float) -> str:
    r1, g1, b1 = _hex_to_rgb(c1)
    r2, g2, b2 = _hex_to_rgb(c2)
    return _rgb_to_hex((r1 + (r2 - r1) * factor, g1 + (g2 - g1) * factor, b1 + (b2 - b1) * factor))


def _is_dark(h: str) -> bool:
    r, g, b = _hex_to_rgb(h)
    return (0.299 * r + 0.587 * g + 0.114 * b) < 128


def _contrast_text(bg: str) -> str:
    return "#0a0a0a" if not _is_dark(bg) else "#ffffff"


def _render_svg_icon(svg_xml: str, size: int = 16) -> QIcon:
    renderer = QSvgRenderer(QByteArray(svg_xml.encode("utf-8")))
    px = QPixmap(size * 2, size * 2)
    px.fill(Qt.GlobalColor.transparent)
    p = QPainter(px)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(p, QRectF(0, 0, size * 2, size * 2))
    p.end()
    px.setDevicePixelRatio(2.0)
    return QIcon(px)


def make_refresh_icon(color: str, size: int = 16) -> QIcon:
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/>
      <path d="M3 3v5h5"/>
      <path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16"/>
      <path d="M16 16h5v5"/>
    </svg>"""
    return _render_svg_icon(svg, size)


def make_speedometer_icon(color: str, size: int = 16) -> QIcon:
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <path d="M12 14l4-4"/>
      <path d="M3.34 19a10 10 0 1 1 17.32 0"/>
      <circle cx="12" cy="14" r="1.4" fill="{color}" stroke="none"/>
    </svg>"""
    return _render_svg_icon(svg, size)


def make_chevron_icon(color: str, expanded: bool, size: int = 14) -> QIcon:
    d = "M6 9l6 6 6-6" if expanded else "M9 6l6 6-6 6"
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
      <path d="{d}"/>
    </svg>"""
    return _render_svg_icon(svg, size)


def make_more_icon(color: str, size: int = 16) -> QIcon:
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="{color}">
      <circle cx="5" cy="12" r="1.8"/>
      <circle cx="12" cy="12" r="1.8"/>
      <circle cx="19" cy="12" r="1.8"/>
    </svg>"""
    return _render_svg_icon(svg, size)


def make_plus_icon(color: str, size: int = 15) -> QIcon:
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.4" stroke-linecap="round">
      <path d="M12 5v14M5 12h14"/>
    </svg>"""
    return _render_svg_icon(svg, size)


_FLAG_CACHE: dict[tuple[str, int], QPixmap] = {}


def load_circular_flag(country_code: str, flags_dir: Path, size: int = 22) -> QPixmap:
    """Render flags/<code>.svg clipped into a crisp circle (cached)."""
    code = (country_code or "").strip().lower()
    if code == "uk":
        code = "gb"
    key = (code, size)
    if key in _FLAG_CACHE:
        return _FLAG_CACHE[key]

    dpr = 2
    px_size = size * dpr
    px = QPixmap(px_size, px_size)
    px.fill(Qt.GlobalColor.transparent)
    p = QPainter(px)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    clip = QPainterPath()
    clip.addEllipse(QRectF(0.5, 0.5, px_size - 1.0, px_size - 1.0))
    p.setClipPath(clip)

    svg_path = flags_dir / f"{code}.svg" if code else None
    if svg_path and svg_path.is_file():
        renderer = QSvgRenderer(str(svg_path))
        if renderer.isValid():
            vb = renderer.viewBoxF()
            if vb.width() > 0 and vb.height() > 0:
                ratio = vb.width() / vb.height()
                if ratio >= 1.0:
                    dw = px_size * ratio
                    dh = px_size
                    dx = -(dw - px_size) / 2.0
                    dy = 0.0
                else:
                    dw = px_size
                    dh = px_size / ratio
                    dx = 0.0
                    dy = -(dh - px_size) / 2.0
                renderer.render(p, QRectF(dx, dy, dw, dh))
            else:
                renderer.render(p, QRectF(0, 0, px_size, px_size))
        else:
            _draw_fallback_globe(p, px_size)
    else:
        _draw_fallback_globe(p, px_size)

    p.end()
    px.setDevicePixelRatio(float(dpr))
    _FLAG_CACHE[key] = px
    return px


def _draw_fallback_globe(p: QPainter, sz: int) -> None:
    p.fillRect(0, 0, sz, sz, QColor("#2a2d34"))
    p.setPen(QPen(QColor("#808694"), 2.0))
    p.setBrush(Qt.BrushStyle.NoBrush)
    m = sz * 0.2
    p.drawEllipse(QRectF(m, m, sz - 2 * m, sz - 2 * m))
    p.drawLine(int(m), sz // 2, int(sz - m), sz // 2)
    p.drawEllipse(QRectF(sz * 0.35, m, sz * 0.3, sz - 2 * m))


def _fmt_bytes(b: int) -> str:
    gb = b / (1024 ** 3)
    if gb >= 1.0:
        return f"{gb:.0f}GB"
    mb = b / (1024 ** 2)
    return f"{mb:.0f}MB"


def _fmt_expire(ts: int) -> str:
    if not ts or ts <= 0:
        return ""
    try:
        return datetime.fromtimestamp(ts).strftime("%d.%m.%Y")
    except Exception:
        return ""


def _scrollbar_colors(color1: str) -> tuple[str, str]:
    dark = _is_dark(color1)
    partner = "#ffffff" if dark else "#000000"
    border_dark = _blend(color1, partner, 0.12)
    border_light = _blend(color1, partner, 0.22)
    icon_normal = _blend(border_dark, border_light, 0.9)
    icon_hover = _blend(color1, partner, 0.55)
    return icon_normal, icon_hover


def _build_radio_css(color1: str, color2: str, text_color: str) -> str:
    dark = _is_dark(color1)
    partner = "#ffffff" if dark else "#000000"
    border = _blend(color1, partner, 0.28)
    bg_card = _blend(color1, partner, 0.065)
    # Qt QSS total indicator size = width + 2*border, so border-radius MUST equal width/2 + border
    # Unchecked: 14 + 2*2 = 18px -> radius 9px (exact circle)
    # Checked:    8 + 2*5 = 18px -> radius 9px (exact filled ring circle)
    return (
        f"QRadioButton {{ color: {text_color}; background: transparent; border: none; spacing: 8px; }}"
        f"QRadioButton:hover {{ color: {color2}; }}"
        f"QRadioButton::indicator {{ width: 14px; height: 14px; border-radius: 9px; "
        f"border: 2px solid {border}; background: {bg_card}; }}"
        f"QRadioButton::indicator:hover {{ border-color: {color2}; }}"
        f"QRadioButton::indicator:checked {{ width: 8px; height: 8px; border-radius: 9px; "
        f"border: 5px solid {color2}; background: {color1}; }}"
    )


def _build_combo_css(color1: str, color2: str, text_color: str) -> str:
    dark = _is_dark(color1)
    partner = "#ffffff" if dark else "#000000"
    bg_card = _blend(color1, partner, 0.065)
    border = _blend(color1, partner, 0.15)
    hover_bg = _blend(color1, partner, 0.14)
    return (
        f"QComboBox {{ background: {bg_card}; color: {text_color}; border: 1px solid {border}; "
        f"border-radius: 6px; padding: 5px 10px; font-size: 12px; min-height: 20px; }}"
        f"QComboBox:hover {{ border-color: {color2}; }}"
        f"QComboBox::drop-down {{ border: none; width: 20px; }}"
        f"QComboBox QAbstractItemView {{ background: {color1}; color: {text_color}; "
        f"border: 1px solid {border}; selection-background-color: {hover_bg}; outline: none; }}"
    )


def _build_spin_css(color1: str, color2: str, text_color: str) -> str:
    dark = _is_dark(color1)
    partner = "#ffffff" if dark else "#000000"
    bg_card = _blend(color1, partner, 0.065)
    border = _blend(color1, partner, 0.15)
    return (
        f"QSpinBox {{ background: {bg_card}; color: {text_color}; border: 1px solid {border}; "
        f"border-radius: 6px; padding: 5px 10px; font-size: 12px; min-height: 20px; }}"
        f"QSpinBox:focus {{ border-color: {color2}; }}"
        f"QSpinBox::up-button, QSpinBox::down-button {{ border: none; width: 16px; background: transparent; }}"
    )


def _field_label(text: str, color: str = "#888888") -> QLabel:
    lbl = QLabel(text)
    lbl.setStyleSheet(f"color: {color}; font-size: 11px; background: transparent; border: none;")
    return lbl


class _ElidingLabel(QLabel):
    """Single-line label that NEVER forces its parent container wider than the viewport."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self._full_text = " ".join((text or "").splitlines()).strip()
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(0)
        if self._full_text:
            self.setToolTip(text)
        self._update_elided()

    def setText(self, text: str):
        self._full_text = " ".join((text or "").splitlines()).strip()
        if self._full_text:
            self.setToolTip(text)
        self._update_elided()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._update_elided()

    def _update_elided(self):
        w = self.width()
        if w <= 10:
            super().setText(self._full_text)
            return
        elided = self.fontMetrics().elidedText(self._full_text, Qt.TextElideMode.ElideRight, w)
        super().setText(elided)


# ══════════════════════════════════════════════════════════════════
#  CONNECT LEFT PANEL — HAPP-STYLE SUBSCRIPTIONS & SERVERS
# ══════════════════════════════════════════════════════════════════

class _ServerRow(QWidget):
    clicked = pyqtSignal(str, str)
    context_requested = pyqtSignal(str, str, QPoint)

    def __init__(
        self,
        sub_id: str,
        node: dict[str, Any],
        flags_dir: Path,
        selected: bool,
        ping_display: str,
        theme: dict[str, str],
    ):
        super().__init__()
        self.sub_id = sub_id
        self.node_id = node.get("id", "")
        self.node = node
        self.selected = selected
        self.ping_display = ping_display
        self.theme = theme
        self.setObjectName("vpnServerRow")
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setFixedHeight(44)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 4, 8, 4)
        lay.setSpacing(8)

        self._flag = QLabel()
        self._flag.setFixedSize(22, 22)
        self._flag.setPixmap(load_circular_flag(node.get("country", ""), flags_dir, 22))
        self._flag.setStyleSheet("background: transparent; border: none;")
        lay.addWidget(self._flag)

        text_lay = QVBoxLayout()
        text_lay.setContentsMargins(0, 0, 0, 0)
        text_lay.setSpacing(1)

        self._lbl_name = _ElidingLabel(node.get("name", "Server"))
        self._lbl_name.setStyleSheet(
            f"font-size: 12px; font-weight: 600; color: {theme['txt_primary']}; background: transparent; border: none;"
        )
        sub_txt = node.get("subtitle") or f"{node.get('protocol','').upper()} / {node.get('network','').upper()}"
        self._lbl_sub = _ElidingLabel(sub_txt)
        self._lbl_sub.setStyleSheet(
            f"font-size: 9px; color: {theme['txt_muted']}; background: transparent; border: none;"
        )
        text_lay.addWidget(self._lbl_name)
        text_lay.addWidget(self._lbl_sub)
        lay.addLayout(text_lay, 1)

        self._lbl_ping = QLabel()
        self._lbl_ping.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._lbl_ping.setFixedWidth(46)
        lay.addWidget(self._lbl_ping)

        self._apply_bg()
        self.update_ping(node.get("ping_ok"), node.get("ping_ms"))

    def _apply_bg(self):
        t = self.theme
        if self.selected:
            self.setStyleSheet(
                f"QWidget#vpnServerRow {{ background: {t['bg_card']}; border-left: 3px solid {t['accent']}; "
                f"border-bottom: 1px solid {t['border_dark']}; border-top: none; border-right: none; }}"
            )
        else:
            self.setStyleSheet(
                f"QWidget#vpnServerRow {{ background: transparent; border-left: 3px solid transparent; "
                f"border-bottom: 1px solid {t['border_dark']}; border-top: none; border-right: none; }}"
                f"QWidget#vpnServerRow:hover {{ background: {t['bg_hover']}; }}"
            )

    def set_pinging(self):
        t = self.theme
        self._lbl_ping.setText("...")
        self._lbl_ping.setStyleSheet(
            f"color: {t['txt_muted']}; font-size: 10px; background: transparent; border: none;"
        )

    def update_ping(self, ok: Any, ms: Any):
        self.node["ping_ok"] = ok
        self.node["ping_ms"] = ms
        t = self.theme
        if ok is None or ms is None:
            self._lbl_ping.setText("")
            return
        if not ok or ms < 0:
            if self.ping_display == "dot":
                self._lbl_ping.setText("●")
                self._lbl_ping.setStyleSheet("color: #e05252; font-size: 11px; background: transparent; border: none;")
            else:
                self._lbl_ping.setText("timeout")
                self._lbl_ping.setStyleSheet("color: #e05252; font-size: 10px; background: transparent; border: none;")
            return
        ms_i = int(ms)
        col = "#4cd964" if ms_i < 150 else ("#f0ad4e" if ms_i < 350 else "#e05252")
        if self.ping_display == "dot":
            self._lbl_ping.setText("●")
            self._lbl_ping.setStyleSheet(f"color: {col}; font-size: 11px; background: transparent; border: none;")
        elif self.ping_display == "time_color":
            self._lbl_ping.setText(f"{ms_i} ms")
            self._lbl_ping.setStyleSheet(f"color: {col}; font-size: 10px; font-weight: 600; background: transparent; border: none;")
        else:
            self._lbl_ping.setText(f"{ms_i} ms")
            self._lbl_ping.setStyleSheet(
                f"color: {t['txt_dim']}; font-size: 10px; background: transparent; border: none;"
            )

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.sub_id, self.node_id)
        elif e.button() == Qt.MouseButton.RightButton:
            self.context_requested.emit(self.sub_id, self.node_id, self.mapToGlobal(e.pos()))


class VpnConfigPanel(QWidget):
    """Happ-style left panel shown on the Connect tab when VPN mode is active."""
    node_selected = pyqtSignal(dict)
    refresh_sub_requested = pyqtSignal(str)
    ping_sub_requested = pyqtSignal(str)
    paste_clipboard_requested = pyqtSignal()
    add_sub_requested = pyqtSignal()
    add_manual_requested = pyqtSignal()
    import_file_requested = pyqtSignal()
    node_deleted = pyqtSignal(str, str)
    sub_deleted = pyqtSignal(str)
    sub_renamed = pyqtSignal(str, str)
    sub_url_edited = pyqtSignal(str, str)
    log_sig = pyqtSignal(str, str)

    def __init__(self, manager: RustTunnelManager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.setObjectName("panelLeft")
        self._color1 = "#0a0a0a"
        self._color2 = "#ffffff"
        self._text_color = "#e0e0e0"
        self._theme: dict[str, str] = {}
        self._rows: dict[str, _ServerRow] = {}
        self._rebuild_theme_dict()

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 12, 10, 10)
        lay.setSpacing(6)

        # Header row: CONFIGS + [refresh | speedometer | +]
        hdr = QHBoxLayout()
        hdr.setContentsMargins(2, 0, 2, 0)
        hdr.setSpacing(4)
        self._lbl_title = QLabel("CONFIGS")
        self._lbl_title.setObjectName("sectionLbl")
        hdr.addWidget(self._lbl_title)
        hdr.addStretch()

        self._btn_refresh_all = self._mk_tool_btn("Обновить все подписки")
        self._btn_refresh_all.clicked.connect(lambda: self.refresh_sub_requested.emit(""))
        self._btn_ping_all = self._mk_tool_btn("Измерить пинг всех серверов")
        self._btn_ping_all.clicked.connect(lambda: self.ping_sub_requested.emit(""))
        self._btn_add = self._mk_tool_btn("Добавить подписку или конфиг (URL / URI / JSON / Base64)")
        self._btn_add.clicked.connect(self._show_add_menu)

        hdr.addWidget(self._btn_refresh_all)
        hdr.addWidget(self._btn_ping_all)
        hdr.addWidget(self._btn_add)
        lay.addLayout(hdr)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)

        self._inner = QWidget()
        self._inner_lay = QVBoxLayout(self._inner)
        self._inner_lay.setContentsMargins(0, 0, 2, 0)
        self._inner_lay.setSpacing(8)
        self._inner_lay.addStretch()
        self._scroll.setWidget(self._inner)
        lay.addWidget(self._scroll, 1)

        self._refresh_header_icons()
        self.rebuild()

    def _mk_tool_btn(self, tip: str) -> QPushButton:
        b = QPushButton()
        b.setFixedSize(24, 24)
        b.setIconSize(QSize(15, 15))
        b.setToolTip(tip)
        b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        b.setStyleSheet(
            "QPushButton { background: transparent; border: none; border-radius: 4px; }"
            "QPushButton:hover { background: rgba(128,128,128,0.18); }"
        )
        return b

    def _rebuild_theme_dict(self):
        dark = _is_dark(self._color1)
        partner = "#ffffff" if dark else "#000000"
        icon_col, icon_hov = _scrollbar_colors(self._color1)
        self._theme = {
            "bg_card": _blend(self._color1, partner, 0.065),
            "bg_tab_bar": _blend(self._color1, partner, 0.035),
            "bg_hover": _blend(self._color1, partner, 0.11),
            "bg_input": _blend(self._color1, partner, 0.05),
            "border_dark": _blend(self._color1, partner, 0.12),
            "border_light": _blend(self._color1, partner, 0.22),
            "accent": self._color2,
            "txt_primary": self._text_color,
            "txt_dim": _blend(self._text_color, self._color1, 0.35),
            "txt_muted": _blend(self._text_color, self._color1, 0.55),
            "icon_scroll": icon_col,
            "icon_scroll_hover": icon_hov,
        }

    def _refresh_header_icons(self):
        c = self._theme["icon_scroll"]
        self._btn_add.setIcon(make_plus_icon(c, 15))
        self._btn_refresh_all.setIcon(make_refresh_icon(c, 15))
        self._btn_ping_all.setIcon(make_speedometer_icon(c, 15))

    def apply_theme(self, color1: str, color2: str, text_color: str):
        self._color1 = color1
        self._color2 = color2
        self._text_color = text_color
        self._rebuild_theme_dict()
        self._refresh_header_icons()
        self.rebuild()

    def _show_add_menu(self):
        menu = QMenu(self)
        p = self.window()
        if hasattr(p, "_current_stylesheet"):
            menu.setStyleSheet(p._current_stylesheet)

        act_clip = QAction("Вставить из буфера обмена", self)
        act_clip.triggered.connect(self.paste_clipboard_requested.emit)
        menu.addAction(act_clip)

        act_sub = QAction("Добавить подписку (URL)...", self)
        act_sub.triggered.connect(self.add_sub_requested.emit)
        menu.addAction(act_sub)

        act_manual = QAction("Ввести вручную (URI / JSON / Base64)...", self)
        act_manual.triggered.connect(self.add_manual_requested.emit)
        menu.addAction(act_manual)

        menu.addSeparator()

        act_file = QAction("Импортировать из файла (.json / .txt)...", self)
        act_file.triggered.connect(self.import_file_requested.emit)
        menu.addAction(act_file)

        menu.exec(self._btn_add.mapToGlobal(QPoint(0, self._btn_add.height() + 2)))

    def mark_pinging(self, node_ids: list[str]):
        for nid in node_ids:
            row = self._rows.get(nid)
            if row:
                row.set_pinging()

    def update_ping_result(self, node_id: str, ok: bool, ms: int):
        row = self._rows.get(node_id)
        if row:
            row.ping_display = self.manager.settings.get("ping_display", "time")
            row.update_ping(ok, ms)

    def rebuild(self):
        self._rows.clear()
        while self._inner_lay.count():
            item = self._inner_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

        subs = self.manager.subscriptions
        t = self._theme
        flags_dir = self.manager.flags_dir()
        ping_display = self.manager.settings.get("ping_display", "time")

        if not subs:
            empty = QWidget()
            el = QVBoxLayout(empty)
            el.setContentsMargins(12, 26, 12, 26)
            el.setSpacing(8)
            lbl = QLabel("Подписок и конфигов пока нет.\nНажмите + справа сверху или выберите:")
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setStyleSheet(f"color: {t['txt_muted']}; font-size: 11px; background: transparent; border: none;")
            el.addWidget(lbl)

            b_clip = QPushButton("Вставить из буфера обмена")
            b_clip.setObjectName("createBtn")
            b_clip.setFixedHeight(34)
            b_clip.setStyleSheet("padding: 0 12px; font-size: 12px;")
            b_clip.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            b_clip.clicked.connect(self.paste_clipboard_requested.emit)
            el.addWidget(b_clip)

            b_add_sub = QPushButton("Добавить подписку (URL)")
            b_add_sub.setObjectName("actionBtn")
            b_add_sub.setFixedHeight(32)
            b_add_sub.setStyleSheet("padding: 0 12px;")
            b_add_sub.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            b_add_sub.clicked.connect(self.add_sub_requested.emit)
            el.addWidget(b_add_sub)

            b_add_uri = QPushButton("Ввести вручную (URI / JSON)")
            b_add_uri.setObjectName("actionBtn")
            b_add_uri.setFixedHeight(32)
            b_add_uri.setStyleSheet("padding: 0 12px;")
            b_add_uri.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            b_add_uri.clicked.connect(self.add_manual_requested.emit)
            el.addWidget(b_add_uri)

            self._inner_lay.addWidget(empty)
            self._inner_lay.addStretch()
            return

        for sub in subs:
            card = self._build_sub_card(sub, flags_dir, ping_display)
            self._inner_lay.addWidget(card)
        self._inner_lay.addStretch()

    def _build_sub_card(self, sub: dict[str, Any], flags_dir: Path, ping_display: str) -> QWidget:
        t = self._theme
        sub_id = sub.get("id", "")
        collapsed = bool(sub.get("collapsed", False))
        is_manual = bool(sub.get("is_manual", False))

        card = QWidget()
        card.setObjectName("vpnSubCard")
        card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        card.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        card.setMinimumWidth(0)
        card.setStyleSheet(
            f"QWidget#vpnSubCard {{ background: {t['bg_tab_bar']}; border: 1px solid {t['border_dark']}; border-radius: 6px; }}"
        )
        clay = QVBoxLayout(card)
        clay.setContentsMargins(0, 0, 0, 0)
        clay.setSpacing(0)

        hdr_w = QWidget()
        hdr_w.setObjectName("vpnSubHdr")
        hdr_w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        hdr_w.setStyleSheet(
            f"QWidget#vpnSubHdr {{ background: {t['bg_card']}; border: none; border-bottom: 1px solid {t['border_dark']}; "
            f"border-top-left-radius: 6px; border-top-right-radius: 6px; }}"
        )
        hlay = QVBoxLayout(hdr_w)
        hlay.setContentsMargins(8, 7, 6, 7)
        hlay.setSpacing(5)

        top = QHBoxLayout()
        top.setSpacing(3)

        btn_chev = QPushButton()
        btn_chev.setFixedSize(18, 18)
        btn_chev.setIcon(make_chevron_icon(t["icon_scroll"], not collapsed, 12))
        btn_chev.setIconSize(QSize(12, 12))
        btn_chev.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn_chev.setStyleSheet("QPushButton { background: transparent; border: none; }")
        btn_chev.clicked.connect(lambda _c=False, sid=sub_id: self._toggle_collapse(sid))
        top.addWidget(btn_chev)

        meta = QVBoxLayout()
        meta.setContentsMargins(0, 0, 0, 0)
        meta.setSpacing(1)
        raw_title = (sub.get("title") or "Subscription").strip()
        title_lines = [ln.strip() for ln in raw_title.splitlines() if ln.strip()]
        main_title = title_lines[0] if title_lines else "Subscription"
        extra_title = " · ".join(title_lines[1:]) if len(title_lines) > 1 else ""

        lbl_name = _ElidingLabel(main_title)
        lbl_name.setToolTip(raw_title)
        lbl_name.setStyleSheet(
            f"font-size: 12px; font-weight: 700; color: {t['txt_primary']}; background: transparent; border: none;"
        )
        meta.addWidget(lbl_name)

        if extra_title:
            lbl_extra = _ElidingLabel(extra_title)
            lbl_extra.setStyleSheet(
                f"font-size: 9px; color: {t['txt_dim']}; background: transparent; border: none;"
            )
            meta.addWidget(lbl_extra)

        updated = sub.get("last_updated", "")
        interval_h = int(sub.get("update_interval_hours") or 0)
        if interval_h > 0:
            sub_info = f"{updated} | Авто - {interval_h}ч."
        elif is_manual:
            sub_info = f"{len(sub.get('nodes', []))} server(s)"
        else:
            sub_info = updated
        lbl_meta = _ElidingLabel(sub_info)
        lbl_meta.setStyleSheet(
            f"font-size: 9px; color: {t['txt_muted']}; background: transparent; border: none;"
        )
        meta.addWidget(lbl_meta)
        top.addLayout(meta, 1)

        if not is_manual and sub.get("url"):
            btn_ref = self._mk_tool_btn("Обновить подписку")
            btn_ref.setFixedSize(22, 22)
            btn_ref.setIcon(make_refresh_icon(t["icon_scroll"], 13))
            btn_ref.setIconSize(QSize(13, 13))
            btn_ref.clicked.connect(lambda _c=False, sid=sub_id: self.refresh_sub_requested.emit(sid))
            top.addWidget(btn_ref)

        btn_ping = self._mk_tool_btn("Измерить пинг группы")
        btn_ping.setFixedSize(22, 22)
        btn_ping.setIcon(make_speedometer_icon(t["icon_scroll"], 13))
        btn_ping.setIconSize(QSize(13, 13))
        btn_ping.clicked.connect(lambda _c=False, sid=sub_id: self.ping_sub_requested.emit(sid))
        top.addWidget(btn_ping)

        btn_more = self._mk_tool_btn("Меню подписки")
        btn_more.setFixedSize(22, 22)
        btn_more.setIcon(make_more_icon(t["icon_scroll"], 13))
        btn_more.setIconSize(QSize(13, 13))
        btn_more.clicked.connect(lambda _c=False, s=sub, b=btn_more: self._show_sub_menu(s, b))
        top.addWidget(btn_more)

        hlay.addLayout(top)

        upload = int(sub.get("upload") or 0)
        download = int(sub.get("download") or 0)
        total = int(sub.get("total") or 0)
        expire = int(sub.get("expire") or 0)
        used = upload + download
        if total > 0 or used > 0 or expire > 0:
            tr_row = QHBoxLayout()
            tr_row.setContentsMargins(0, 0, 0, 0)
            tr_row.setSpacing(6)
            bar = QProgressBar()
            bar.setFixedHeight(14)
            bar.setMinimumWidth(60)
            bar.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            bar.setTextVisible(True)
            if total > 0:
                pct = min(100, int(used * 100 / total))
                bar.setMaximum(100)
                bar.setValue(pct)
                bar.setFormat(f"{_fmt_bytes(used)} / {_fmt_bytes(total)}")
            else:
                bar.setMaximum(100)
                bar.setValue(0)
                bar.setFormat(f"{_fmt_bytes(used)} / ∞")
            bar.setStyleSheet(
                f"QProgressBar {{ background: {t['bg_input']}; border: 1px solid {t['border_light']}; "
                f"border-radius: 7px; font-size: 9px; color: {t['txt_primary']}; text-align: center; }}"
                f"QProgressBar::chunk {{ background: {t['accent']}; border-radius: 6px; }}"
            )
            tr_row.addWidget(bar, 1)

            exp_str = _fmt_expire(expire)
            if exp_str:
                lbl_exp = QLabel(f"до {exp_str}")
                lbl_exp.setStyleSheet(
                    f"font-size: 9px; color: {t['txt_dim']}; background: transparent; border: none;"
                )
                tr_row.addWidget(lbl_exp)
            hlay.addLayout(tr_row)

        clay.addWidget(hdr_w)

        if not collapsed:
            nodes = sub.get("nodes", [])
            if not nodes:
                lbl_e = QLabel("No servers")
                lbl_e.setAlignment(Qt.AlignmentFlag.AlignCenter)
                lbl_e.setStyleSheet(
                    f"color: {t['txt_muted']}; font-size: 11px; padding: 10px; background: transparent; border: none;"
                )
                clay.addWidget(lbl_e)
            for node in nodes:
                is_sel = (
                    self.manager.selected_sub_id == sub_id
                    and self.manager.selected_node_id == node.get("id")
                )
                row = _ServerRow(sub_id, node, flags_dir, is_sel, ping_display, t)
                row.clicked.connect(self._on_row_clicked)
                row.context_requested.connect(self._on_row_context)
                self._rows[node.get("id", "")] = row
                clay.addWidget(row)

        return card

    def _toggle_collapse(self, sub_id: str):
        for s in self.manager.subscriptions:
            if s.get("id") == sub_id:
                s["collapsed"] = not bool(s.get("collapsed", False))
                self.manager.save_subscriptions()
                break
        self.rebuild()

    def _on_row_clicked(self, sub_id: str, node_id: str):
        self.manager.select_node(sub_id, node_id)
        _, node = self.manager.get_selected_node()
        self.rebuild()
        if node:
            self.node_selected.emit(node)

    def _on_row_context(self, sub_id: str, node_id: str, global_pos: QPoint):
        menu = QMenu(self)
        p = self.window()
        if hasattr(p, "_current_stylesheet"):
            menu.setStyleSheet(p._current_stylesheet)
        act_sel = QAction("Выбрать", self)
        act_sel.triggered.connect(lambda: self._on_row_clicked(sub_id, node_id))
        menu.addAction(act_sel)

        node_obj = None
        for s in self.manager.subscriptions:
            if s.get("id") == sub_id:
                for n in s.get("nodes", []):
                    if n.get("id") == node_id:
                        node_obj = n
                        break
        if node_obj:
            act_copy = QAction("Копировать ссылку", self)
            act_copy.triggered.connect(lambda: self._copy_text(node_obj.get("raw_uri", "")))
            menu.addAction(act_copy)
        menu.addSeparator()
        name = node_obj.get("name", "server") if node_obj else "server"
        act_del = QAction(f'Delete "{name}"', self)
        act_del.triggered.connect(lambda: self.node_deleted.emit(sub_id, node_id))
        menu.addAction(act_del)
        menu.exec(global_pos)

    def _show_sub_menu(self, sub: dict[str, Any], btn: QPushButton):
        sub_id = sub.get("id", "")
        menu = QMenu(self)
        p = self.window()
        if hasattr(p, "_current_stylesheet"):
            menu.setStyleSheet(p._current_stylesheet)
        if not sub.get("is_manual"):
            act_ref = QAction("Обновить", self)
            act_ref.triggered.connect(lambda: self.refresh_sub_requested.emit(sub_id))
            menu.addAction(act_ref)
        act_ping = QAction("Пинг группы", self)
        act_ping.triggered.connect(lambda: self.ping_sub_requested.emit(sub_id))
        menu.addAction(act_ping)
        act_add_srv = QAction("Добавить вручную (URI / JSON)...", self)
        act_add_srv.triggered.connect(self.add_manual_requested.emit)
        menu.addAction(act_add_srv)
        menu.addSeparator()
        act_ren = QAction("Переименовать", self)
        act_ren.triggered.connect(lambda: self._rename_sub(sub))
        menu.addAction(act_ren)
        if not sub.get("is_manual"):
            act_url = QAction("Изменить URL", self)
            act_url.triggered.connect(lambda: self._edit_sub_url(sub))
            menu.addAction(act_url)
            act_copy = QAction("Копировать URL", self)
            act_copy.triggered.connect(lambda: self._copy_text(sub.get("url", "")))
            menu.addAction(act_copy)
        menu.addSeparator()
        act_del = QAction(f'Delete "{sub.get("title", "Subscription")}"', self)
        act_del.triggered.connect(lambda: self.sub_deleted.emit(sub_id))
        menu.addAction(act_del)
        menu.exec(btn.mapToGlobal(QPoint(0, btn.height() + 2)))

    def _rename_sub(self, sub: dict[str, Any]):
        new_name, ok = QInputDialog.getText(
            self, "Переименовать подписку", "Название:", text=sub.get("title", "")
        )
        if ok and new_name.strip():
            self.sub_renamed.emit(sub.get("id", ""), new_name.strip())

    def _edit_sub_url(self, sub: dict[str, Any]):
        new_url, ok = QInputDialog.getText(
            self, "Изменить URL подписки", "URL:", text=sub.get("url", "")
        )
        if ok and new_url.strip():
            self.sub_url_edited.emit(sub.get("id", ""), new_url.strip())

    def _copy_text(self, text: str):
        from PyQt6.QtWidgets import QApplication
        if text:
            QApplication.clipboard().setText(text)
            self.log_sig.emit("Copied to clipboard.", "dim")


# ══════════════════════════════════════════════════════════════════
#  MANUAL IMPORT DIALOG (URL / VLESS / TROJAN / Xray JSON / Base64)
# ══════════════════════════════════════════════════════════════════

class ManualImportDialog(QDialog):
    def __init__(self, stylesheet: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Добавить конфиг / подписку")
        self.setFixedSize(480, 320)
        self.setStyleSheet(stylesheet)
        self.text_value = ""

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)

        lbl = QLabel("ВВЕДИТЕ URL, VLESS://, TROJAN://, BASE64 ИЛИ XRAY JSON")
        lbl.setObjectName("sectionLbl")
        lay.addWidget(lbl)

        self._editor = QTextEdit()
        self._editor.setObjectName("settingText")
        self._editor.setPlaceholderText(
            "Поддерживаемые форматы:\n"
            "• https://example.com/sub (ссылка на подписку)\n"
            "• vless://... или trojan://... (одна или несколько строк)\n"
            "• Xray JSON (объект конфига, outbound или массив)\n"
            "• Base64-подписка"
        )
        lay.addWidget(self._editor, 1)

        btns = QHBoxLayout()
        b_paste = QPushButton("Вставить из буфера")
        b_paste.setObjectName("actionBtn")
        b_paste.setFixedHeight(32)
        b_paste.setStyleSheet("padding: 0 14px;")
        b_paste.clicked.connect(self._paste)
        btns.addWidget(b_paste)
        btns.addStretch()
        b_cancel = QPushButton("Отмена")
        b_cancel.setObjectName("actionBtn")
        b_cancel.setFixedHeight(32)
        b_cancel.setStyleSheet("padding: 0 16px;")
        b_cancel.clicked.connect(self.reject)
        b_ok = QPushButton("Добавить")
        b_ok.setObjectName("createBtn")
        b_ok.setFixedHeight(32)
        b_ok.setStyleSheet("padding: 0 18px;")
        b_ok.clicked.connect(self._submit)
        btns.addWidget(b_cancel)
        btns.addWidget(b_ok)
        lay.addLayout(btns)

    def _paste(self):
        from PyQt6.QtWidgets import QApplication
        txt = QApplication.clipboard().text()
        if txt:
            self._editor.setPlainText(txt)

    def _submit(self):
        val = self._editor.toPlainText().strip()
        if val:
            self.text_value = val
            self.accept()


# ══════════════════════════════════════════════════════════════════
#  INBOUNDS DIALOG
# ══════════════════════════════════════════════════════════════════

class InboundsDialog(QDialog):
    def __init__(self, manager: RustTunnelManager, toggle_cls, stylesheet: str, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.setWindowTitle("Inbounds")
        self.setFixedSize(360, 260)
        self.setStyleSheet(stylesheet)
        s = manager.settings

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(12)

        lbl = QLabel("LOCAL INBOUNDS (XRAY)")
        lbl.setObjectName("sectionLbl")
        lay.addWidget(lbl)

        r1 = QHBoxLayout()
        r1.addWidget(_field_label("Listen address"))
        r1.addStretch()
        self._ed_addr = QLineEdit(str(s.get("listen_addr", "127.0.0.1")))
        self._ed_addr.setFixedWidth(150)
        r1.addWidget(self._ed_addr)
        lay.addLayout(r1)

        r2 = QHBoxLayout()
        r2.addWidget(_field_label("SOCKS5 port"))
        r2.addStretch()
        self._sp_socks = QSpinBox()
        self._sp_socks.setRange(1, 65535)
        self._sp_socks.setValue(int(s.get("socks_port", 10808)))
        self._sp_socks.setFixedWidth(150)
        r2.addWidget(self._sp_socks)
        lay.addLayout(r2)

        r3 = QHBoxLayout()
        r3.addWidget(_field_label("HTTP port"))
        r3.addStretch()
        self._sp_http = QSpinBox()
        self._sp_http.setRange(1, 65535)
        self._sp_http.setValue(int(s.get("http_port", 10809)))
        self._sp_http.setFixedWidth(150)
        r3.addWidget(self._sp_http)
        lay.addLayout(r3)

        hint = QLabel("Укажите 0.0.0.0, чтобы разрешить подключения из локальной сети.")
        hint.setWordWrap(True)
        hint.setObjectName("infoLbl")
        lay.addWidget(hint)

        lay.addStretch()
        btns = QHBoxLayout()
        btns.addStretch()
        b_cancel = QPushButton("Отмена")
        b_cancel.setObjectName("actionBtn")
        b_cancel.setFixedHeight(32)
        b_cancel.setStyleSheet("padding: 0 16px;")
        b_cancel.clicked.connect(self.reject)
        b_save = QPushButton("Сохранить")
        b_save.setObjectName("createBtn")
        b_save.setFixedHeight(32)
        b_save.setStyleSheet("padding: 0 18px;")
        b_save.clicked.connect(self._save)
        btns.addWidget(b_cancel)
        btns.addWidget(b_save)
        lay.addLayout(btns)

    def _save(self):
        self.manager.settings["listen_addr"] = self._ed_addr.text().strip() or "127.0.0.1"
        self.manager.settings["socks_port"] = int(self._sp_socks.value())
        self.manager.settings["http_port"] = int(self._sp_http.value())
        self.manager.save_settings()
        self.accept()


# ══════════════════════════════════════════════════════════════════
#  VPN SETTINGS TAB — EXACT UTILS 2-PANEL UI/UX
# ══════════════════════════════════════════════════════════════════

class VpnSettingsPage(QWidget):
    settings_changed = pyqtSignal()
    _core_status_sig = pyqtSignal(dict)

    def __init__(self, manager: RustTunnelManager, toggle_cls, parent=None):
        super().__init__(parent)
        self.manager = manager
        self._toggle_cls = toggle_cls
        self._core_status_sig.connect(self._apply_core_status)
        self._core_check_running = False
        self._core_checked_once = False
        self._color1 = "#0a0a0a"
        self._color2 = "#ffffff"
        self._text_color = "#e0e0e0"
        self._toggles: list[Any] = []
        self._field_labels: list[QLabel] = []
        self._radios: list[QRadioButton] = []
        self._combos: list[QComboBox] = []
        self._spins: list[QSpinBox] = []
        s = manager.settings

        hlay = QHBoxLayout(self)
        hlay.setContentsMargins(0, 0, 0, 0)
        hlay.setSpacing(0)

        # ── Left panel: Core status, Inbounds, DNS, Proxy/TUN (matches Utils!) ──
        left = QWidget()
        left.setObjectName("panelLeft")
        ll = QVBoxLayout(left)
        ll.setContentsMargins(16, 14, 16, 14)
        ll.setSpacing(10)

        lbl_core = QLabel("XRAY CORE")
        lbl_core.setObjectName("sectionLbl")
        ll.addWidget(lbl_core)

        self._status_box = QWidget()
        self._status_box.setObjectName("vpnStatusBox")
        self._status_box.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        sl = QVBoxLayout(self._status_box)
        sl.setContentsMargins(12, 10, 12, 10)
        sl.setSpacing(6)

        self._lbl_core_title = QLabel("● READY")
        self._lbl_core_title.setStyleSheet(
            "font-size: 13px; font-weight: 700; background: transparent; border: none;"
        )
        sl.addWidget(self._lbl_core_title)

        self._lbl_inbounds_summary = QLabel()
        self._lbl_inbounds_summary.setStyleSheet(
            "font-size: 11px; background: transparent; border: none;"
        )
        sl.addWidget(self._lbl_inbounds_summary)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        self._btn_inbounds = QPushButton("Inbounds")
        self._btn_inbounds.setObjectName("actionBtn")
        self._btn_inbounds.setFixedHeight(32)
        self._btn_inbounds.setStyleSheet("padding: 0 12px;")
        self._btn_inbounds.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._btn_inbounds.clicked.connect(self._open_inbounds_dialog)

        self._btn_check_core = QPushButton("Check")
        self._btn_check_core.setObjectName("actionBtn")
        self._btn_check_core.setFixedHeight(32)
        self._btn_check_core.setStyleSheet("padding: 0 12px;")
        self._btn_check_core.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._btn_check_core.clicked.connect(lambda: self.refresh_core_status(force=True))

        btn_row.addWidget(self._btn_inbounds, 1)
        btn_row.addWidget(self._btn_check_core)
        sl.addLayout(btn_row)
        ll.addWidget(self._status_box)

        ll.addSpacing(4)

        lbl_net = QLabel("NETWORK")
        lbl_net.setObjectName("sectionLbl")
        ll.addWidget(lbl_net)

        col_dns = QVBoxLayout()
        col_dns.setSpacing(4)
        col_dns.addWidget(self._mk_flbl("DNS сервер"))
        self._ed_dns = QLineEdit(str(s.get("dns_server", "https://1.1.1.1/dns-query")))
        self._ed_dns.editingFinished.connect(
            lambda: self._set("dns_server", self._ed_dns.text().strip() or "https://1.1.1.1/dns-query")
        )
        col_dns.addWidget(self._ed_dns)
        ll.addLayout(col_dns)

        ll.addSpacing(2)

        self._chk_sysproxy = QCheckBox("Системный прокси Windows")
        self._chk_sysproxy.setChecked(bool(s.get("system_proxy", True)))
        self._chk_sysproxy.toggled.connect(lambda v: self._set("system_proxy", v))
        ll.addWidget(self._chk_sysproxy)

        self._lbl_tunnel_mode_info = QLabel()
        self._lbl_tunnel_mode_info.setWordWrap(True)
        self._lbl_tunnel_mode_info.setStyleSheet(
            "font-size: 11px; font-weight: 600; background: transparent; border: none;"
        )
        ll.addWidget(self._lbl_tunnel_mode_info)

        tun_hint = QLabel(
            "Режим TUN (wintun.dll) включается автоматически при выборе "
            "For the selected ones или Bypassing applications во вкладке Tunnel."
        )
        tun_hint.setWordWrap(True)
        tun_hint.setObjectName("infoLbl")
        ll.addWidget(tun_hint)

        ll.addStretch()

        self._btn_reset = QPushButton("Сбросить по умолчанию")
        self._btn_reset.setObjectName("actionBtn")
        self._btn_reset.setFixedHeight(32)
        self._btn_reset.setStyleSheet("padding: 0 12px;")
        self._btn_reset.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._btn_reset.clicked.connect(self._reset_defaults)
        ll.addWidget(self._btn_reset)

        hlay.addWidget(left, 35)

        # ── Right panel: Fragmentation + Ping (exact Utils scrollable form!) ──
        right = QWidget()
        right.setObjectName("panelRight")
        rl_outer = QVBoxLayout(right)
        rl_outer.setContentsMargins(0, 0, 0, 0)
        rl_outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        cl = QVBoxLayout(content)
        cl.setContentsMargins(20, 14, 22, 18)
        cl.setSpacing(12)

        # ── SECTION 1: ФРАГМЕНТАЦИЯ (XRAY) ────────────────────────
        lbl_frag = QLabel("ФРАГМЕНТАЦИЯ (XRAY)")
        lbl_frag.setObjectName("sectionLbl")
        cl.addWidget(lbl_frag)

        frag_top = QHBoxLayout()
        frag_top.setSpacing(12)
        self._sw_frag = self._mk_toggle(bool(s.get("fragment_enabled", True)))
        self._lbl_frag_st = QLabel("Вкл." if self._sw_frag.isChecked() else "Выкл.")
        self._lbl_frag_st.setStyleSheet("font-size: 12px; font-weight: 600; background: transparent; border: none;")
        self._sw_frag.toggled.connect(self._on_frag_toggled)
        frag_top.addWidget(self._mk_title_lbl("Включить фрагментацию"))
        frag_top.addStretch()
        frag_top.addWidget(self._lbl_frag_st)
        frag_top.addWidget(self._sw_frag)
        cl.addLayout(frag_top)

        grid_f = QGridLayout()
        grid_f.setHorizontalSpacing(12)
        grid_f.setVerticalSpacing(10)

        self._cb_frag_type = self._mk_combo(["Xray"], s.get("fragment_type", "Xray"))
        self._cb_frag_type.currentTextChanged.connect(lambda v: self._set("fragment_type", v))
        grid_f.addLayout(self._mk_col("Тип", self._cb_frag_type), 0, 0)

        self._cb_frag_packets = self._mk_combo(
            ["tlshello", "1-1", "1-2", "1-3", "1-5", "tlshello+1-3"],
            s.get("fragment_packets", "tlshello"),
        )
        self._cb_frag_packets.currentTextChanged.connect(lambda v: self._set("fragment_packets", v))
        grid_f.addLayout(self._mk_col("Пакеты фрагментации", self._cb_frag_packets), 0, 1)

        self._ed_frag_len = QLineEdit(str(s.get("fragment_length", "50-100")))
        self._ed_frag_len.editingFinished.connect(lambda: self._set("fragment_length", self._ed_frag_len.text().strip() or "50-100"))
        grid_f.addLayout(self._mk_col("Длина фрагмента (мин-макс)", self._ed_frag_len), 1, 0)

        self._ed_frag_delay = QLineEdit(str(s.get("fragment_interval", "10-20")))
        self._ed_frag_delay.editingFinished.connect(lambda: self._set("fragment_interval", self._ed_frag_delay.text().strip() or "10-20"))
        grid_f.addLayout(self._mk_col("Задержка фрагментации (мин-макс)", self._ed_frag_delay), 1, 1)

        self._ed_frag_max = QLineEdit(str(s.get("fragment_max_split", "100-200")))
        self._ed_frag_max.editingFinished.connect(lambda: self._set("fragment_max_split", self._ed_frag_max.text().strip() or "100-200"))
        grid_f.addLayout(self._mk_col("Макс. разделение (мин-макс)", self._ed_frag_max), 2, 0)

        self._cb_pref_ip = self._mk_combo(["IPv4", "IPv6", "Auto"], s.get("preferred_ip", "IPv4"))
        self._cb_pref_ip.currentTextChanged.connect(lambda v: self._set("preferred_ip", v))
        grid_f.addLayout(self._mk_col("Предпочитаемый тип IP", self._cb_pref_ip), 2, 1)

        grid_f.setColumnStretch(0, 1)
        grid_f.setColumnStretch(1, 1)
        cl.addLayout(grid_f)

        toggles_row = QHBoxLayout()
        toggles_row.setSpacing(20)

        self._sw_noise = self._mk_toggle(bool(s.get("noise_enabled", False)))
        self._lbl_noise_st = QLabel("Вкл." if self._sw_noise.isChecked() else "Выкл.")
        self._lbl_noise_st.setStyleSheet("font-size: 11px; background: transparent; border: none;")
        self._sw_noise.toggled.connect(self._on_noise_toggled)
        n_box = QHBoxLayout()
        n_box.setSpacing(8)
        n_box.addWidget(self._mk_flbl("Шумы"))
        n_box.addWidget(self._sw_noise)
        n_box.addWidget(self._lbl_noise_st)
        toggles_row.addLayout(n_box)

        self._sw_mux = self._mk_toggle(bool(s.get("mux_enabled", False)))
        self._lbl_mux_st = QLabel("Вкл." if self._sw_mux.isChecked() else "Выкл.")
        self._lbl_mux_st.setStyleSheet("font-size: 11px; background: transparent; border: none;")
        self._sw_mux.toggled.connect(self._on_mux_toggled)
        m_box = QHBoxLayout()
        m_box.setSpacing(8)
        m_box.addWidget(self._mk_flbl("Мультиплексор"))
        m_box.addWidget(self._sw_mux)
        m_box.addWidget(self._lbl_mux_st)
        toggles_row.addLayout(m_box)
        toggles_row.addStretch()
        cl.addLayout(toggles_row)

        # Visual separator between Fragmentation and Ping
        cl.addSpacing(8)
        self._sep_mid = QFrame()
        self._sep_mid.setObjectName("vpnDivider")
        self._sep_mid.setFixedHeight(1)
        cl.addWidget(self._sep_mid)
        cl.addSpacing(8)

        # ── SECTION 2: ПИНГ ────────────────────────────────────────
        lbl_ping = QLabel("ПИНГ")
        lbl_ping.setObjectName("sectionLbl")
        cl.addWidget(lbl_ping)

        cl.addWidget(self._mk_flbl("Тип пинга"))
        ping_grid = QGridLayout()
        ping_grid.setHorizontalSpacing(16)
        ping_grid.setVerticalSpacing(6)
        self._ping_grp = QButtonGroup(self)
        cur_pt = s.get("ping_type", "get")
        for idx, (key, title) in enumerate([
            ("get", "via Proxy GET"),
            ("head", "via Proxy HEAD"),
            ("tcp", "TCP"),
            ("icmp", "ICMP"),
        ]):
            rb = QRadioButton(title)
            rb.setChecked(cur_pt == key)
            rb.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            rb.toggled.connect(lambda chk, k=key: self._set("ping_type", k) if chk else None)
            self._ping_grp.addButton(rb)
            self._radios.append(rb)
            ping_grid.addWidget(rb, idx // 2, idx % 2)
        cl.addLayout(ping_grid)

        grid_p = QGridLayout()
        grid_p.setHorizontalSpacing(12)
        grid_p.setVerticalSpacing(10)

        self._cb_ping_mode = self._mk_combo(["default", "double", "keepalive"], s.get("ping_proxy_mode", "default"))
        self._cb_ping_mode.currentTextChanged.connect(lambda v: self._set("ping_proxy_mode", v))
        grid_p.addLayout(self._mk_col("Режим (via Proxy)", self._cb_ping_mode), 0, 0)

        self._sp_timeout = QSpinBox()
        self._sp_timeout.setRange(500, 15000)
        self._sp_timeout.setSingleStep(500)
        self._sp_timeout.setValue(int(s.get("ping_timeout_ms", 4000)))
        self._sp_timeout.valueChanged.connect(lambda v: self._set("ping_timeout_ms", int(v)))
        self._spins.append(self._sp_timeout)
        grid_p.addLayout(self._mk_col("Таймаут пинга (мс)", self._sp_timeout), 0, 1)
        grid_p.setColumnStretch(0, 1)
        grid_p.setColumnStretch(1, 1)
        cl.addLayout(grid_p)

        ping_hint = QLabel(
            "double — 2 запроса без Keep-Alive (берётся лучший, быстрее за счёт кэша DNS). "
            "keepalive — 2 запроса по одному TLS-соединению."
        )
        ping_hint.setWordWrap(True)
        ping_hint.setObjectName("infoLbl")
        cl.addWidget(ping_hint)

        grid_u = QGridLayout()
        grid_u.setHorizontalSpacing(12)
        grid_u.setVerticalSpacing(10)

        self._ed_test_url = QLineEdit(str(s.get("ping_test_url", "https://www.gstatic.com/generate_204")))
        self._ed_test_url.editingFinished.connect(
            lambda: self._set("ping_test_url", self._ed_test_url.text().strip() or "https://www.gstatic.com/generate_204")
        )
        grid_u.addLayout(self._mk_col("Тестовый URL (via Proxy)", self._ed_test_url), 0, 0)

        disp_map = {"Время": "time", "Время + цвет": "time_color", "Точка": "dot"}
        rev_map = {v: k for k, v in disp_map.items()}
        self._cb_ping_disp = self._mk_combo(list(disp_map.keys()), rev_map.get(s.get("ping_display", "time"), "Время"))
        self._cb_ping_disp.currentTextChanged.connect(lambda v: self._set("ping_display", disp_map.get(v, "time")))
        grid_u.addLayout(self._mk_col("Результат пинга", self._cb_ping_disp), 0, 1)

        grid_u.setColumnStretch(0, 2)
        grid_u.setColumnStretch(1, 1)
        cl.addLayout(grid_u)

        cl.addStretch()
        scroll.setWidget(content)
        rl_outer.addWidget(scroll)
        hlay.addWidget(right, 65)

        self._refresh_inbounds_summary()
        self.refresh_tunnel_mode_label()
        self.apply_theme(self._color1, self._color2, self._text_color)
        self._apply_core_status({"xray_found": True, "wintun_found": True})
        self.refresh_core_status()

    def _mk_flbl(self, text: str) -> QLabel:
        lbl = _field_label(text)
        self._field_labels.append(lbl)
        return lbl

    def _mk_title_lbl(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setStyleSheet("font-size: 12px; font-weight: 600; background: transparent; border: none;")
        return lbl

    def _mk_col(self, label_text: str, widget: QWidget) -> QVBoxLayout:
        col = QVBoxLayout()
        col.setSpacing(4)
        col.addWidget(self._mk_flbl(label_text))
        col.addWidget(widget)
        return col

    def _mk_toggle(self, checked: bool):
        sw = self._toggle_cls(checked=checked)
        self._toggles.append(sw)
        return sw

    def _mk_combo(self, items: list[str], current: str) -> QComboBox:
        cb = QComboBox()
        cb.addItems(items)
        idx = cb.findText(current)
        if idx >= 0:
            cb.setCurrentIndex(idx)
        cb.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._combos.append(cb)
        return cb

    def _set(self, key: str, value: Any):
        self.manager.settings[key] = value
        self.manager.save_settings()
        self.settings_changed.emit()

    def _on_frag_toggled(self, v: bool):
        self._lbl_frag_st.setText("Вкл." if v else "Выкл.")
        self._set("fragment_enabled", v)

    def _on_noise_toggled(self, v: bool):
        self._lbl_noise_st.setText("Вкл." if v else "Выкл.")
        self._set("noise_enabled", v)

    def _on_mux_toggled(self, v: bool):
        self._lbl_mux_st.setText("Вкл." if v else "Выкл.")
        self._set("mux_enabled", v)

    def _refresh_inbounds_summary(self):
        s = self.manager.settings
        self._lbl_inbounds_summary.setText(
            f"SOCKS:{s.get('socks_port', 10808)}  ·  HTTP:{s.get('http_port', 10809)}"
        )

    def _open_inbounds_dialog(self):
        p = self.window()
        ss = getattr(p, "_current_stylesheet", "")
        dlg = InboundsDialog(self.manager, self._toggle_cls, ss, self)
        if dlg.exec():
            self._refresh_inbounds_summary()
            self.settings_changed.emit()

    def _reset_defaults(self):
        from vpn_service import default_vpn_settings
        d = default_vpn_settings()
        self.manager.settings = d
        self.manager.save_settings()

        self._sw_frag.setChecked(d["fragment_enabled"])
        self._sw_noise.setChecked(d["noise_enabled"])
        self._sw_mux.setChecked(d["mux_enabled"])
        self._cb_frag_type.setCurrentText(d["fragment_type"])
        self._cb_frag_packets.setCurrentText(d["fragment_packets"])
        self._ed_frag_len.setText(d["fragment_length"])
        self._ed_frag_delay.setText(d["fragment_interval"])
        self._ed_frag_max.setText(d["fragment_max_split"])
        self._cb_pref_ip.setCurrentText(d["preferred_ip"])
        self._cb_ping_mode.setCurrentText(d["ping_proxy_mode"])
        self._ed_test_url.setText(d["ping_test_url"])
        self._sp_timeout.setValue(d["ping_timeout_ms"])
        self._cb_ping_disp.setCurrentText("Время")
        self._ed_dns.setText(d["dns_server"])
        self._chk_sysproxy.setChecked(d["system_proxy"])
        self._refresh_inbounds_summary()
        self.refresh_tunnel_mode_label()
        self.settings_changed.emit()

    def refresh_tunnel_mode_label(self):
        mode = self.manager.tunnel.get("mode", "default")
        if mode == "selected":
            txt = "Транспорт: Per-App TUN (Selected)"
        elif mode == "bypass":
            txt = "Транспорт: Per-App TUN (Bypass)"
        else:
            txt = "Транспорт: System Proxy (Default)"
        self._lbl_tunnel_mode_info.setText(txt)
        dim = _blend(self._text_color, self._color1, 0.30)
        self._lbl_tunnel_mode_info.setStyleSheet(
            f"color: {dim}; font-size: 11px; font-weight: 600; background: transparent; border: none;"
        )

    def refresh_core_status(self, force: bool = False):
        if self._core_check_running:
            return
        if self._core_checked_once and not force:
            return
        self._core_check_running = True
        import threading

        def _check():
            try:
                st = self.manager.status()
            except Exception:
                st = {"xray_found": False, "wintun_found": False}
            self._core_status_sig.emit(st)

        threading.Thread(target=_check, daemon=True).start()

    def _apply_core_status(self, st: dict):
        self._core_check_running = False
        if "xray_found" in st:
            self._core_checked_once = True
        xr = st.get("xray_found", False)
        wt = st.get("wintun_found", False)
        rt = bool(self.manager.exe_path())
        ok_all = rt and xr
        self._lbl_core_title.setText("● READY" if ok_all else "○ MISSING CORE")
        col = "#4cd964" if ok_all else "#e05252"
        self._lbl_core_title.setStyleSheet(
            f"color: {col}; font-size: 13px; font-weight: 700; background: transparent; border: none;"
        )

    def apply_theme(self, color1: str, color2: str, text_color: str):
        self._color1 = color1
        self._color2 = color2
        self._text_color = text_color
        dark = _is_dark(color1)
        partner = "#ffffff" if dark else "#000000"
        bg_box = _blend(color1, partner, 0.05)
        border = _blend(color1, partner, 0.14)
        dim = _blend(text_color, color1, 0.35)
        muted = _blend(text_color, color1, 0.50)

        self._status_box.setStyleSheet(
            f"QWidget#vpnStatusBox {{ background: {bg_box}; border: 1px solid {border}; border-radius: 6px; }}"
        )
        self._lbl_inbounds_summary.setStyleSheet(
            f"color: {muted}; font-size: 11px; background: transparent; border: none;"
        )
        self.refresh_tunnel_mode_label()
        self._sep_mid.setStyleSheet(f"QFrame#vpnDivider {{ background: {border}; border: none; }}")
        for lbl in self._field_labels:
            lbl.setStyleSheet(f"color: {dim}; font-size: 11px; background: transparent; border: none;")
        for sw in self._toggles:
            sw.set_colors(color2, color1)
        combo_ss = _build_combo_css(color1, color2, text_color)
        for cb in self._combos:
            cb.setStyleSheet(combo_ss)
        spin_ss = _build_spin_css(color1, color2, text_color)
        for sp in self._spins:
            sp.setStyleSheet(spin_ss)
        radio_ss = _build_radio_css(color1, color2, text_color)
        for rb in self._radios:
            rb.setStyleSheet(radio_ss)


# ══════════════════════════════════════════════════════════════════
#  PROCESS PICKER DIALOG (for Tunnel tab)
# ══════════════════════════════════════════════════════════════════

class ProcessPickerDialog(QDialog):
    def __init__(self, stylesheet: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Выбор процесса")
        self.setFixedSize(500, 460)
        self.setStyleSheet(stylesheet)
        self.selected_app: dict[str, str] | None = None
        self._icon_provider = QFileIconProvider()
        self._all_procs: list[dict[str, Any]] = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)

        lbl = QLabel("ЗАПУЩЕННЫЕ ПРИЛОЖЕНИЯ И ПРОЦЕССЫ")
        lbl.setObjectName("sectionLbl")
        lay.addWidget(lbl)

        self._search = QLineEdit()
        self._search.setPlaceholderText("Поиск по имени или пути...")
        self._search.textChanged.connect(self._filter)
        lay.addWidget(self._search)

        self._list = QListWidget()
        self._list.setIconSize(QSize(24, 24))
        self._list.itemDoubleClicked.connect(lambda _item: self._accept_selected())
        lay.addWidget(self._list, 1)

        btns = QHBoxLayout()
        b_ref = QPushButton("Обновить")
        b_ref.setObjectName("actionBtn")
        b_ref.setFixedHeight(32)
        b_ref.setStyleSheet("padding: 0 14px;")
        b_ref.clicked.connect(self._load_processes)
        btns.addWidget(b_ref)
        btns.addStretch()
        b_cancel = QPushButton("Отмена")
        b_cancel.setObjectName("actionBtn")
        b_cancel.setFixedHeight(32)
        b_cancel.setStyleSheet("padding: 0 16px;")
        b_cancel.clicked.connect(self.reject)
        b_ok = QPushButton("Добавить")
        b_ok.setObjectName("createBtn")
        b_ok.setFixedHeight(32)
        b_ok.setStyleSheet("padding: 0 18px;")
        b_ok.clicked.connect(self._accept_selected)
        btns.addWidget(b_cancel)
        btns.addWidget(b_ok)
        lay.addLayout(btns)

        self._load_processes()

    def _load_processes(self):
        seen_paths: set[str] = set()
        procs: list[dict[str, Any]] = []
        for p in psutil.process_iter(["pid", "name", "exe"]):
            try:
                exe = p.info.get("exe")
                name = p.info.get("name") or ""
                if not exe or not name:
                    continue
                low = exe.lower()
                if low in seen_paths or not low.endswith(".exe"):
                    continue
                seen_paths.add(low)
                procs.append(
                    {
                        "name": Path(exe).stem,
                        "exe_name": name,
                        "path": exe,
                        "pid": p.info.get("pid", 0),
                    }
                )
            except Exception:
                continue
        procs.sort(key=lambda x: x["name"].lower())
        self._all_procs = procs
        self._filter(self._search.text())

    def _filter(self, query: str):
        q = (query or "").strip().lower()
        self._list.clear()
        for p in self._all_procs:
            if q and q not in p["name"].lower() and q not in p["path"].lower():
                continue
            item = QListWidgetItem(f"{p['name']}   (PID {p['pid']})\n{p['path']}")
            icon = self._icon_provider.icon(QFileInfo(p["path"]))
            if not icon.isNull():
                item.setIcon(icon)
            item.setData(Qt.ItemDataRole.UserRole, {"name": p["name"], "path": p["path"]})
            self._list.addItem(item)

    def _accept_selected(self):
        item = self._list.currentItem()
        if item:
            self.selected_app = item.data(Qt.ItemDataRole.UserRole)
            self.accept()


# ══════════════════════════════════════════════════════════════════
#  TUNNEL TAB — EXACT UTILS 2-PANEL UI/UX (Add button FIRST!)
# ══════════════════════════════════════════════════════════════════

class VpnTunnelPage(QWidget):
    tunnel_changed = pyqtSignal()

    def __init__(self, manager: RustTunnelManager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self._color1 = "#0a0a0a"
        self._color2 = "#ffffff"
        self._text_color = "#e0e0e0"
        self._icon_provider = QFileIconProvider()
        self._mode_cards: dict[str, QWidget] = {}
        self._mode_radios: dict[str, QRadioButton] = {}
        self._mode_descs: list[QLabel] = []

        hlay = QHBoxLayout(self)
        hlay.setContentsMargins(0, 0, 0, 0)
        hlay.setSpacing(0)

        # ── Left panel: 3 routing mode cards (matches Utils!) ──
        left = QWidget()
        left.setObjectName("panelLeft")
        ll = QVBoxLayout(left)
        ll.setContentsMargins(16, 14, 16, 14)
        ll.setSpacing(10)

        lbl_mode = QLabel("РЕЖИМ МАРШРУТИЗАЦИИ")
        lbl_mode.setObjectName("sectionLbl")
        ll.addWidget(lbl_mode)

        cur_mode = self.manager.tunnel.get("mode", "default")
        self._grp = QButtonGroup(self)
        modes = [
            (
                "default",
                "Default",
                "Ко всем приложениям применяются общие настройки туннеля.",
            ),
            (
                "selected",
                "For the selected ones",
                "Через VPN-туннель идёт только трафик выбранных приложений. Остальные — напрямую.",
            ),
            (
                "bypass",
                "Bypassing applications",
                "Выбранные приложения идут в обход VPN напрямую. Остальные — через прокси.",
            ),
        ]

        for key, title, desc in modes:
            card = QWidget()
            card.setObjectName("tunnelModeCard")
            card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
            card.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            cl = QVBoxLayout(card)
            cl.setContentsMargins(12, 10, 12, 10)
            cl.setSpacing(4)

            rb = QRadioButton(title)
            rb.setChecked(cur_mode == key)
            rb.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            rb.toggled.connect(lambda chk, k=key: self._on_mode_changed(k) if chk else None)
            self._grp.addButton(rb)
            cl.addWidget(rb)

            lbl_d = QLabel(desc)
            lbl_d.setWordWrap(True)
            lbl_d.setStyleSheet(
                "font-size: 11px; padding-left: 22px; background: transparent; border: none;"
            )
            cl.addWidget(lbl_d)
            self._mode_descs.append(lbl_d)

            card.mousePressEvent = lambda _e, r=rb: r.setChecked(True)
            self._mode_cards[key] = card
            self._mode_radios[key] = rb
            ll.addWidget(card)

        ll.addStretch()

        self._lbl_count = QLabel()
        self._lbl_count.setObjectName("infoLbl")
        ll.addWidget(self._lbl_count)

        hlay.addWidget(left, 38)

        # ── Right panel: ADD BUTTON FIRST + apps list ──
        right = QWidget()
        right.setObjectName("panelRight")
        rl = QVBoxLayout(right)
        rl.setContentsMargins(18, 14, 18, 14)
        rl.setSpacing(8)

        apps_hdr = QHBoxLayout()
        apps_hdr.setSpacing(10)
        lbl_apps = QLabel("ВЫБРАННЫЕ ПРИЛОЖЕНИЯ")
        lbl_apps.setObjectName("sectionLbl")
        apps_hdr.addWidget(lbl_apps)
        apps_hdr.addStretch()

        self._btn_add_app = QPushButton("Добавить приложение")
        self._btn_add_app.setObjectName("createBtn")
        self._btn_add_app.setFixedHeight(32)
        self._btn_add_app.setMinimumWidth(168)
        self._btn_add_app.setIconSize(QSize(14, 14))
        self._btn_add_app.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._btn_add_app.clicked.connect(self._show_add_app_menu)
        apps_hdr.addWidget(self._btn_add_app)
        rl.addLayout(apps_hdr)

        hint_lbl = QLabel("Нажмите ПКМ по приложению, чтобы удалить его из туннеля.")
        hint_lbl.setObjectName("infoLbl")
        hint_lbl.setStyleSheet("font-size: 11px; background: transparent; border: none;")
        rl.addWidget(hint_lbl)

        self._apps_list = QListWidget()
        self._apps_list.setIconSize(QSize(24, 24))
        self._apps_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._apps_list.customContextMenuRequested.connect(self._on_app_context_menu)
        rl.addWidget(self._apps_list, 1)

        hlay.addWidget(right, 62)

        self._reload_apps()
        self.apply_theme(self._color1, self._color2, self._text_color)

    def _on_mode_changed(self, mode: str):
        self.manager.tunnel["mode"] = mode
        self.manager.save_tunnel()
        self._refresh_card_styles()
        self.tunnel_changed.emit()

    def _show_add_app_menu(self):
        menu = QMenu(self)
        p = self.window()
        if hasattr(p, "_current_stylesheet"):
            menu.setStyleSheet(p._current_stylesheet)

        act_exe = QAction("Выбрать .exe файл на ПК...", self)
        act_exe.triggered.connect(self._add_exe_file)
        act_proc = QAction("Выбрать из списка процессов...", self)
        act_proc.triggered.connect(self._add_from_processes)
        menu.addAction(act_exe)
        menu.addAction(act_proc)
        menu.exec(self._btn_add_app.mapToGlobal(QPoint(0, self._btn_add_app.height() + 2)))

    def _add_exe_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Выберите исполняемый файл",
            "",
            "Executables (*.exe);;All files (*.*)",
        )
        if not path:
            return
        self._append_app(Path(path).stem, path)

    def _add_from_processes(self):
        p = self.window()
        ss = getattr(p, "_current_stylesheet", "")
        dlg = ProcessPickerDialog(ss, self)
        if dlg.exec() and dlg.selected_app:
            self._append_app(dlg.selected_app["name"], dlg.selected_app["path"])

    def _append_app(self, name: str, path: str):
        apps = self.manager.tunnel.setdefault("apps", [])
        norm = path.strip().lower()
        if any((a.get("path", "").strip().lower() == norm) for a in apps):
            return
        apps.append({"name": name, "path": path})
        self.manager.save_tunnel()
        self._reload_apps()
        self.tunnel_changed.emit()

    def _reload_apps(self):
        self._apps_list.clear()
        apps = self.manager.tunnel.get("apps", [])
        for app in apps:
            name = app.get("name", "App")
            path = app.get("path", "")
            item = QListWidgetItem(f"{name}\n{path}")
            if path and Path(path).exists():
                icon = self._icon_provider.icon(QFileInfo(path))
                if not icon.isNull():
                    item.setIcon(icon)
            item.setData(Qt.ItemDataRole.UserRole, path)
            self._apps_list.addItem(item)
        self._lbl_count.setText(f"Добавлено приложений: {len(apps)}")

    def _on_app_context_menu(self, pos: QPoint):
        item = self._apps_list.itemAt(pos)
        if not item:
            return
        self._apps_list.setCurrentItem(item)
        path = item.data(Qt.ItemDataRole.UserRole) or ""
        name = Path(path).stem if path else item.text().splitlines()[0]

        menu = QMenu(self)
        p = self.window()
        if hasattr(p, "_current_stylesheet"):
            menu.setStyleSheet(p._current_stylesheet)
        act_del = QAction(f'Delete "{name}"', self)
        act_del.triggered.connect(lambda: self._delete_app(path))
        menu.addAction(act_del)
        menu.exec(self._apps_list.mapToGlobal(pos))

    def _delete_app(self, path: str):
        apps = self.manager.tunnel.get("apps", [])
        self.manager.tunnel["apps"] = [a for a in apps if a.get("path", "") != path]
        self.manager.save_tunnel()
        self._reload_apps()
        self.tunnel_changed.emit()

    def _refresh_card_styles(self):
        dark = _is_dark(self._color1)
        partner = "#ffffff" if dark else "#000000"
        bg_card = _blend(self._color1, partner, 0.05)
        bg_sel = _blend(self._color1, partner, 0.09)
        border = _blend(self._color1, partner, 0.13)
        dim = _blend(self._text_color, self._color1, 0.42)
        cur = self.manager.tunnel.get("mode", "default")
        radio_ss = _build_radio_css(self._color1, self._color2, self._text_color) + " QRadioButton { font-size: 12px; font-weight: 600; }"

        for key, card in self._mode_cards.items():
            if key == cur:
                card.setStyleSheet(
                    f"QWidget#tunnelModeCard {{ background: {bg_sel}; border: 1px solid {self._color2}; border-radius: 6px; }}"
                )
            else:
                card.setStyleSheet(
                    f"QWidget#tunnelModeCard {{ background: {bg_card}; border: 1px solid {border}; border-radius: 6px; }}"
                )
            self._mode_radios[key].setStyleSheet(radio_ss)

        for lbl_d in self._mode_descs:
            lbl_d.setStyleSheet(
                f"color: {dim}; font-size: 10px; padding-left: 22px; background: transparent; border: none;"
            )

    def apply_theme(self, color1: str, color2: str, text_color: str):
        self._color1 = color1
        self._color2 = color2
        self._text_color = text_color
        self._refresh_card_styles()

        txt_on_accent = _contrast_text(color2)
        hover_accent = _blend(color2, color1, 0.15)
        self._btn_add_app.setIcon(make_plus_icon(txt_on_accent, 14))
        self._btn_add_app.setStyleSheet(
            f"QPushButton {{ background: {color2}; color: {txt_on_accent}; border: none; "
            f"border-radius: 6px; padding: 0 14px; font-size: 12px; font-weight: 600; }}"
            f"QPushButton:hover {{ background: {hover_accent}; }}"
        )
