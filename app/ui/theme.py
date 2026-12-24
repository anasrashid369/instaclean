"""InstaClean design system: tokens, fonts, icons and the generated stylesheet.

Every colour, size and spacing value used by the UI is defined here once. Widgets refer to
object names (``setObjectName("…")``) or to :data:`T`; they never hard-code colours.
See DESIGN_SYSTEM.md for the rationale behind each token.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from functools import cache
from pathlib import Path

# --------------------------------------------------------------------------- tokens


@dataclass(frozen=True)
class Tokens:
    # Surfaces (darkest → lightest)
    bg: str = "#111315"
    sidebar: str = "#15181B"
    surface: str = "#1B1F23"
    surface_2: str = "#22272B"
    surface_hover: str = "#262C31"
    selection: str = "#28323A"
    # Text
    text: str = "#F1F3F4"
    text_2: str = "#9AA3AA"
    muted: str = "#808A92"  # ≥4.5:1 on surface and bg (WCAG AA)
    # Lines
    border: str = "#30363B"
    border_soft: str = "#252A2F"
    border_hover: str = "#3A4147"  # hovered controls, scrollbar handles
    border_strong: str = "#4A5259"  # checkbox outlines, hovered handles, "none" bars
    row_hover: str = "#20252A"
    focus_table: str = "#33414D"
    text_selection: str = "#2F4A63"
    # Semantic
    accent: str = "#65C995"  # meaningful actions and positive statuses only
    accent_hover: str = "#78D4A5"
    accent_pressed: str = "#55B583"
    on_accent: str = "#0D1A13"
    warning: str = "#E6B65C"
    danger: str = "#E47777"
    info: str = "#75A9E8"  # focus rings, links, informational notes
    # Tinted fills/borders for semantic containers (each derived from its hue on bg)
    accent_disabled_bg: str = "#2A3A31"
    accent_disabled_fg: str = "#6F8A7B"
    danger_border: str = "#5A3434"
    danger_hover: str = "#2A1D1D"
    warning_border: str = "#5A4A28"
    notice_bg: str = "#1D2A36"
    notice_border: str = "#2C4258"
    warn_bg: str = "#2B2518"
    warn_border: str = "#4E4122"
    # Type scale (px)
    fs_title: int = 24
    fs_section: int = 16
    fs_card: int = 14
    fs_body: int = 13
    fs_meta: int = 12
    fs_metric: int = 22
    # Spacing scale (px) and geometry
    s1: int = 4
    s2: int = 8
    s3: int = 12
    s4: int = 16
    s5: int = 24
    s6: int = 32
    radius: int = 6
    radius_lg: int = 8
    row_height: int = 32
    control_height: int = 30
    sidebar_width: int = 216


T = Tokens()

#: Status tones → colour. "none" draws a hollow ring: used for uncertain states so that
#: "we don't know" never looks like a confirmed result.
TONES: dict[str, str] = {
    "positive": T.accent,
    "warning": T.warning,
    "danger": T.danger,
    "info": T.info,
    "neutral": T.text_2,
    "none": T.muted,
}

FONT_FAMILY = "Inter"
FALLBACK_FAMILY = "Segoe UI"

# --------------------------------------------------------------------------- assets


def asset_dir() -> Path:
    """``assets/`` both from source and inside a PyInstaller bundle."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base) / "assets"
    return Path(__file__).resolve().parents[2] / "assets"


@cache
def load_fonts() -> str:
    """Register the bundled Inter faces; returns the family actually available."""
    from PySide6.QtGui import QFontDatabase

    ok = False
    for name in ("Inter-Regular.ttf", "Inter-Medium.ttf", "Inter-SemiBold.ttf"):
        path = asset_dir() / "fonts" / name
        if path.exists() and QFontDatabase.addApplicationFont(str(path)) != -1:
            ok = True
    return FONT_FAMILY if ok else FALLBACK_FAMILY


@cache
def _svg(name: str) -> str:
    return (asset_dir() / "icons" / f"{name}.svg").read_text(encoding="utf-8")


@cache
def pixmap(name: str, color: str = T.text_2, size: int = 16, stroke: float = 2.0):  # type: ignore[no-untyped-def]
    """Render a Lucide icon in *color* at *size* logical px (crisp on HiDPI)."""
    from PySide6.QtCore import QByteArray, Qt
    from PySide6.QtGui import QGuiApplication, QPainter, QPixmap
    from PySide6.QtSvg import QSvgRenderer

    svg = _svg(name).replace("currentColor", color).replace(
        'stroke-width="2"', f'stroke-width="{stroke}"')
    app = QGuiApplication.instance()
    ratio = app.devicePixelRatio() if app is not None else 1.0  # type: ignore[attr-defined]
    pm = QPixmap(int(size * ratio), int(size * ratio))
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    QSvgRenderer(QByteArray(svg.encode("utf-8"))).render(painter)
    painter.end()
    pm.setDevicePixelRatio(ratio)
    return pm


def icon(name: str, color: str = T.text_2, size: int = 16, *, active: str | None = None,
         disabled: str | None = T.muted):  # type: ignore[no-untyped-def]
    """QIcon with optional colours for the selected/active and disabled states."""
    from PySide6.QtGui import QIcon

    ic = QIcon()
    ic.addPixmap(pixmap(name, color, size), QIcon.Mode.Normal)
    if active:
        ic.addPixmap(pixmap(name, active, size), QIcon.Mode.Selected)
        ic.addPixmap(pixmap(name, active, size), QIcon.Mode.Active)
    if disabled:
        ic.addPixmap(pixmap(name, disabled, size), QIcon.Mode.Disabled)
    return ic


@cache
def dot(tone: str, size: int = 8):  # type: ignore[no-untyped-def]
    """Small status marker: filled for known states, hollow ring for uncertain ones."""
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen, QPixmap

    app = QGuiApplication.instance()
    ratio = app.devicePixelRatio() if app is not None else 1.0  # type: ignore[attr-defined]
    box = 14  # icon box; the dot is centred inside
    pm = QPixmap(int(box * ratio), int(box * ratio))
    pm.fill(Qt.GlobalColor.transparent)
    pm.setDevicePixelRatio(ratio)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    color = QColor(TONES.get(tone, T.muted))
    r = QRectF((box - size) / 2, (box - size) / 2, size, size)
    if tone == "none":
        p.setPen(QPen(color, 1.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        r.adjust(0.7, 0.7, -0.7, -0.7)
    else:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
    p.drawEllipse(r)
    p.end()
    return pm


def _icon_file(name: str, color: str, size: int = 14) -> str:
    """QSS ``image:`` needs a file: render once into a per-user cache directory."""
    import tempfile

    out = Path(tempfile.gettempdir()) / "instaclean-ui-cache"
    out.mkdir(exist_ok=True)
    path = out / f"{name}-{color.lstrip('#')}-{size}.png"
    if not path.exists():
        pixmap(name, color, size, 2.5).save(str(path))
    return path.as_posix()


# --------------------------------------------------------------------------- stylesheet


def build_stylesheet(t: Tokens = T, family: str = FONT_FAMILY) -> str:
    chevron = _icon_file("chevron-down", t.text_2)
    up = _icon_file("chevron-up", t.text_2, 12)
    down = _icon_file("chevron-down", t.text_2, 12)
    check = _icon_file("check", t.on_accent, 12)
    return f"""
* {{ font-family: "{family}", "{FALLBACK_FAMILY}"; font-size: {t.fs_body}px; }}
QWidget {{ color: {t.text}; background: transparent; }}
QMainWindow, #content, QDialog, QMessageBox, #runWindow {{ background: {t.bg}; }}
QToolTip {{ background: {t.surface_2}; color: {t.text}; border: 1px solid {t.border};
            padding: 6px 8px; border-radius: {t.radius}px; }}

/* ---------------------------------------------------------------- shell */
#sidebar {{ background: {t.sidebar}; border-right: 1px solid {t.border_soft}; }}
#brand {{ font-size: 15px; font-weight: 600; color: {t.text}; }}
#brandMark {{ background: transparent; }}
#modeBadge {{ color: {t.warning}; border: 1px solid {t.warning_border}; border-radius: {t.radius}px;
              padding: 3px 8px; font-size: {t.fs_meta}px; font-weight: 500; }}
#nav {{ background: transparent; border: none; outline: none; }}
#nav::item {{ color: {t.text_2}; padding: 6px 10px; margin: 1px 8px; border-radius: {t.radius}px;
              min-height: 20px; }}
#nav::item:hover {{ background: {t.surface}; color: {t.text}; }}
#nav::item:selected {{ background: {t.surface_2}; color: {t.text}; }}
#nav::item:disabled {{ color: {t.muted}; font-size: 11px; font-weight: 600; background: transparent;
                       padding: 14px 10px 4px 10px; }}
#nav:focus {{ outline: none; }}
#sidebarFooter {{ color: {t.muted}; font-size: 11px; }}
QStatusBar {{ background: {t.sidebar}; color: {t.muted}; border-top: 1px solid {t.border_soft};
              font-size: {t.fs_meta}px; }}
QStatusBar::item {{ border: none; }}

/* ---------------------------------------------------------------- type */
#pageTitle {{ font-size: {t.fs_title}px; font-weight: 600; color: {t.text}; }}
#pageSubtitle, #muted {{ color: {t.text_2}; }}
#meta {{ color: {t.muted}; font-size: {t.fs_meta}px; }}
#runUsername {{ font-size: 22px; font-weight: 600; }}
#sectionTitle {{ font-size: {t.fs_section}px; font-weight: 600; }}
#cardTitle {{ font-size: {t.fs_card}px; font-weight: 600; }}
#error {{ color: {t.danger}; }}
#success {{ color: {t.accent}; }}
#notice {{ background: {t.notice_bg}; border: 1px solid {t.notice_border};
           border-radius: {t.radius}px;
           padding: 8px 12px; color: {t.text}; }}
#noticeWarn {{ background: {t.warn_bg}; border: 1px solid {t.warn_border};
               border-radius: {t.radius}px;
               padding: 8px 12px; color: {t.text}; }}

/* ---------------------------------------------------------------- panels */
#panel, QGroupBox {{ background: {t.surface}; border: 1px solid {t.border_soft};
                    border-radius: {t.radius_lg}px; }}
QGroupBox {{ margin-top: 22px; padding: {t.s3}px; padding-top: {t.s4}px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 2px; top: 0px; padding: 0 2px;
                    color: {t.text_2}; font-weight: 600; font-size: {t.fs_meta}px; }}
#metricStrip {{ background: {t.surface}; border: 1px solid {t.border_soft};
                border-radius: {t.radius_lg}px; }}
#metric {{ background: transparent; border: none; }}
#metricValue {{ font-size: {t.fs_metric}px; font-weight: 600; color: {t.text}; }}
#metricLabel {{ color: {t.text_2}; font-size: {t.fs_meta}px; }}
#metricHint {{ color: {t.muted}; font-size: 11px; }}
#divider {{ background: {t.border_soft}; }}
#num {{ font-weight: 500; color: {t.text}; }}

/* ---------------------------------------------------------------- buttons */
QPushButton {{ background: {t.surface_2}; color: {t.text}; border: 1px solid {t.border};
               border-radius: {t.radius}px; padding: 0 12px;
               min-height: {t.control_height - 2}px; }}
QPushButton:hover {{ background: {t.surface_hover}; border-color: {t.border_hover}; }}
QPushButton:pressed {{ background: {t.surface}; }}
QPushButton:focus {{ border-color: {t.info}; }}
QPushButton:disabled {{ color: {t.muted}; background: {t.surface}; border-color: {t.border_soft}; }}
QPushButton#primary {{ background: {t.accent}; color: {t.on_accent}; border-color: {t.accent};
                       font-weight: 600; }}
QPushButton#primary:hover {{ background: {t.accent_hover}; border-color: {t.accent_hover}; }}
QPushButton#primary:pressed {{ background: {t.accent_pressed}; }}
QPushButton#primary:focus {{ border: 1px solid {t.text}; }}
QPushButton#primary:disabled {{ background: {t.accent_disabled_bg}; color: {t.accent_disabled_fg};
    border-color: {t.accent_disabled_bg}; }}
QPushButton#danger {{ color: {t.danger}; background: transparent;
    border-color: {t.danger_border}; }}
QPushButton#danger:hover {{ background: {t.danger_hover}; }}
QPushButton#ghost {{ background: transparent; border-color: transparent; color: {t.text_2}; }}
QPushButton#ghost:hover {{ background: {t.surface_2}; color: {t.text}; }}
QPushButton#link {{ background: transparent; border: none; color: {t.info}; padding: 0 4px;
                    min-height: 0; }}
QPushButton#link:hover {{ color: {t.text}; }}

/* ---------------------------------------------------------------- inputs */
QLineEdit, QComboBox, QSpinBox, QPlainTextEdit, QTextEdit {{
    background: {t.surface}; color: {t.text}; border: 1px solid {t.border};
    border-radius: {t.radius}px; padding: 0 8px; min-height: {t.control_height - 2}px;
    selection-background-color: {t.text_selection}; selection-color: {t.text}; }}
QPlainTextEdit, QTextEdit {{ padding: 6px 8px; }}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover {{ border-color: {t.border_hover}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus, QTextEdit:focus {{
    border-color: {t.info}; }}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{ color: {t.muted};
    background: {t.bg}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox::down-arrow {{ image: url({chevron}); width: 14px; height: 14px; }}
QComboBox QAbstractItemView {{ background: {t.surface_2}; border: 1px solid {t.border};
    selection-background-color: {t.selection}; selection-color: {t.text}; outline: none;
    padding: 4px; }}
QSpinBox {{ padding-right: 22px; max-width: 180px; }}
QSpinBox::up-button, QSpinBox::down-button {{ subcontrol-origin: border; width: 20px;
    border: none; background: transparent; }}
QSpinBox::up-button {{ subcontrol-position: top right; }}
QSpinBox::down-button {{ subcontrol-position: bottom right; }}
QSpinBox::up-arrow {{ image: url({up}); width: 10px; height: 10px; }}
QSpinBox::down-arrow {{ image: url({down}); width: 10px; height: 10px; }}
QCheckBox, QRadioButton {{ spacing: 8px; color: {t.text}; background: transparent;
    min-height: 20px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {t.border_strong};
    border-radius: 4px; background: {t.surface}; }}
QCheckBox::indicator:hover {{ border-color: {t.text_2}; }}
QCheckBox::indicator:focus {{ border-color: {t.info}; }}
QCheckBox::indicator:checked {{ background: {t.accent}; border-color: {t.accent};
    image: url({check}); }}
QCheckBox:disabled {{ color: {t.muted}; }}
QCheckBox::indicator:disabled {{ border-color: {t.border}; background: {t.bg}; }}

/* ---------------------------------------------------------------- tables */
QTableView {{ background: {t.surface}; border: 1px solid {t.border_soft};
    border-radius: {t.radius_lg}px; gridline-color: transparent; outline: none;
    selection-background-color: {t.selection}; selection-color: {t.text};
    alternate-background-color: {t.surface}; }}
QTableView::item {{ border-bottom: 1px solid {t.border_soft}; padding: 0 8px; }}
QTableView::item:hover {{ background: {t.row_hover}; }}
QTableView::item:selected {{ background: {t.selection}; color: {t.text}; }}
QTableView:focus {{ border-color: {t.focus_table}; }}
QHeaderView {{ background: transparent; border: none; }}
QHeaderView::section {{ background: {t.surface}; color: {t.text_2}; border: none;
    border-bottom: 1px solid {t.border}; padding: 0 8px; height: 32px;
    font-size: {t.fs_meta}px; font-weight: 500; }}
QHeaderView::section:hover {{ color: {t.text}; }}
QHeaderView::down-arrow, QHeaderView::up-arrow {{ width: 10px; height: 10px;
    subcontrol-position: center right; right: 6px; }}
QHeaderView::down-arrow {{ image: url({down}); }}
QHeaderView::up-arrow {{ image: url({up}); }}
QTableCornerButton::section {{ background: {t.surface}; border: none; }}
QListWidget#list {{ background: {t.surface}; border: 1px solid {t.border_soft};
    border-radius: {t.radius_lg}px; outline: none; padding: 4px; }}
QListWidget#list::item {{ padding: 6px 8px; border-radius: {t.radius}px; }}
QListWidget#list::item:selected {{ background: {t.selection}; color: {t.text}; }}

/* ---------------------------------------------------------------- scrollbars */
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle {{ background: {t.border_hover}; border-radius: 3px; min-height: 28px;
    min-width: 28px; }}
QScrollBar::handle:hover {{ background: {t.border_strong}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}

/* ---------------------------------------------------------------- tabs, text, menus */
QTabWidget::pane {{ border: none; top: -1px; }}
QTabBar {{ background: transparent; qproperty-drawBase: 0; }}
QTabWidget::tab-bar {{ left: 0px; }}
QTabBar::tab {{ background: transparent; color: {t.text_2}; padding: 8px 2px; margin-right: 18px;
    border: none; border-bottom: 2px solid transparent; }}
QTabBar::tab:hover {{ color: {t.text}; }}
QTabBar::tab:selected {{ color: {t.text}; border-bottom: 2px solid {t.accent}; }}
QTextBrowser {{ background: {t.surface}; border: 1px solid {t.border_soft};
    border-radius: {t.radius_lg}px; padding: 4px 8px; }}
QMenu {{ background: {t.surface_2}; border: 1px solid {t.border}; padding: 4px;
    border-radius: {t.radius}px; }}
QMenu::item {{ padding: 6px 24px 6px 10px; border-radius: 4px; }}
QMenu::item:selected {{ background: {t.selection}; }}
QMenu::item:disabled {{ color: {t.muted}; }}
QMenu::separator {{ height: 1px; background: {t.border}; margin: 4px 6px; }}
QMenu::icon {{ padding-left: 6px; }}
QSplitter::handle {{ background: transparent; }}
QSplitter::handle:horizontal {{ width: 8px; }}
QProgressBar {{ background: {t.surface_2}; border: none; border-radius: 3px; height: 6px;
    text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {t.accent}; border-radius: 2px; }}
QProgressBar[tone="warning"]::chunk {{ background: {t.warning}; }}
QProgressBar[tone="danger"]::chunk {{ background: {t.danger}; }}
QProgressBar[tone="info"]::chunk {{ background: {t.info}; }}
QProgressBar[tone="neutral"]::chunk {{ background: {t.text_2}; }}
QProgressBar[tone="none"]::chunk {{ background: {t.border_strong}; }}
QFormLayout QLabel {{ color: {t.text_2}; }}

/* ---------------------------------------------------------------- feedback */
#toast {{ background: {t.surface_2}; border: 1px solid {t.border};
          border-radius: {t.radius_lg}px; }}
#toastText {{ color: {t.text}; }}
#emptyState {{ background: {t.surface}; border: 1px dashed {t.border};
               border-radius: {t.radius_lg}px; }}
#emptyTitle {{ font-size: {t.fs_card}px; font-weight: 600; color: {t.text}; }}
#emptyBody {{ color: {t.text_2}; }}
#bar {{ background: {t.surface_2}; border-radius: 2px; }}
#kbd {{ color: {t.text_2}; background: {t.surface_2}; border: 1px solid {t.border};
        border-radius: 4px; padding: 0 5px; font-size: 11px; }}
"""


def palette():  # type: ignore[no-untyped-def]
    """Dark QPalette so natively drawn parts (dialogs, text documents) match the theme."""
    from PySide6.QtGui import QColor, QPalette

    p = QPalette()
    role = QPalette.ColorRole
    for r, c in ((role.Window, T.bg), (role.Base, T.surface), (role.AlternateBase, T.surface),
                 (role.Text, T.text), (role.WindowText, T.text), (role.Button, T.surface_2),
                 (role.ButtonText, T.text), (role.ToolTipBase, T.surface_2),
                 (role.ToolTipText, T.text), (role.Highlight, T.selection),
                 (role.HighlightedText, T.text), (role.PlaceholderText, T.muted),
                 (role.Link, T.info), (role.BrightText, T.text), (role.Mid, T.border)):
        p.setColor(r, QColor(c))
    p.setColor(QPalette.ColorGroup.Disabled, role.Text, QColor(T.muted))
    p.setColor(QPalette.ColorGroup.Disabled, role.ButtonText, QColor(T.muted))
    p.setColor(QPalette.ColorGroup.Disabled, role.WindowText, QColor(T.muted))
    return p


def apply_theme(app) -> None:  # type: ignore[no-untyped-def]
    """Fusion style + dark palette + bundled font + generated stylesheet."""
    from PySide6.QtGui import QFont

    app.setStyle("Fusion")
    app.setPalette(palette())
    family = load_fonts()
    font = QFont(family)
    font.setPixelSize(T.fs_body)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    app.setFont(font)
    app.setStyleSheet(build_stylesheet(T, family))


def link(href: str, text: str) -> str:
    """Rich-text link in the theme's link colour (QLabel ignores the stylesheet for <a>)."""
    import html

    return (f"<a href='{html.escape(href)}' style='color:{T.info}; text-decoration:none'>"
            f"{html.escape(text)}</a>")


#: HTML snippets inside QTextBrowser use these (no stylesheet access there).
HTML_CSS = f"""
h3 {{ font-size: {T.fs_section}px; font-weight: 600; margin: 0 0 4px 0; color: {T.text}; }}
h4 {{ font-size: {T.fs_meta}px; font-weight: 600; color: {T.text_2}; margin: 14px 0 4px 0; }}
p {{ margin: 2px 0; color: {T.text}; }}
.muted {{ color: {T.text_2}; }}
.meta {{ color: {T.muted}; font-size: {T.fs_meta}px; }}
.pos {{ color: {T.accent}; }} .warn {{ color: {T.warning}; }} .bad {{ color: {T.danger}; }}
.info {{ color: {T.info}; }}
td {{ padding: 2px 12px 2px 0; vertical-align: top; }}
ul {{ margin: 2px 0 2px -18px; }} li {{ margin: 1px 0; color: {T.text_2}; }}
a {{ color: {T.info}; text-decoration: none; }}
"""
