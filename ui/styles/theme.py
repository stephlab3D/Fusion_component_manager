"""Thème sombre cyan : palette, feuille de style Qt et icônes SVG recolorées."""
from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

from config.paths import RESOURCE_DIR

BG = "#0a1017"
SIDEBAR = "#0d151e"
PANEL = "#111c27"
RAISED = "#172534"
BORDER = "#213345"
TEXT = "#dce8f1"
MUTED = "#8299ac"
ACCENT = "#35d0f0"
ACCENT_DIM = "#14485a"
OK = "#5fd39a"
WARN = "#f0b54a"
DANGER = "#f0685f"

_ICONS = (RESOURCE_DIR / "assets" / "icons").as_posix()

_QSS = f"""
* {{ font-family: "Segoe UI"; font-size: 13px; color: {TEXT}; outline: none; }}
QMainWindow, QDialog, #page {{ background: {BG}; }}
QLabel {{ background: transparent; }}
#title {{ font-family: "Bahnschrift"; font-size: 24px; font-weight: 600; padding-top: 3px; }}
#section {{ font-family: "Bahnschrift"; font-size: 15px; color: {TEXT}; padding-top: 3px; }}
#muted {{ color: {MUTED}; }}
#warn {{ color: {WARN}; }}
#brand {{ font-family: "Bahnschrift"; font-size: 16px; font-weight: 600; color: {ACCENT}; }}
#sidebar {{ background: {SIDEBAR}; border-right: 1px solid {BORDER}; }}
#panel {{ background: {PANEL}; border: 1px solid {BORDER}; border-radius: 8px; }}
#statValue {{ font-family: "Bahnschrift"; font-size: 27px; font-weight: 600; }}

#nav {{ text-align: left; padding: 9px 12px; border: none; border-left: 3px solid transparent;
        background: transparent; color: {MUTED}; border-radius: 0; }}
#nav:hover {{ background: {PANEL}; color: {TEXT}; }}
#nav:checked {{ background: {PANEL}; color: {TEXT}; border-left-color: {ACCENT}; }}

QPushButton, QToolButton {{ background: {RAISED}; border: 1px solid {BORDER}; border-radius: 6px; padding: 7px 13px; }}
QToolButton {{ padding: 6px; }}
QPushButton:hover, QToolButton:hover {{ border-color: {ACCENT}; }}
QPushButton:pressed, QToolButton:pressed {{ background: {ACCENT_DIM}; }}
QPushButton:focus, QToolButton:focus {{ border-color: {ACCENT}; }}
QPushButton:disabled, QToolButton:disabled {{ color: #4c6073; background: {PANEL}; border-color: {PANEL}; }}
QPushButton#primary {{ background: {ACCENT}; color: #04141b; border-color: {ACCENT}; font-weight: 600; }}
QPushButton#primary:hover {{ background: #6fe0f7; }}
QPushButton#danger:hover {{ border-color: {DANGER}; color: {DANGER}; }}
QToolButton:checked {{ background: {ACCENT_DIM}; border-color: {ACCENT}; }}

QLineEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    background: {PANEL}; border: 1px solid {BORDER}; border-radius: 6px; padding: 6px 9px;
    selection-background-color: {ACCENT_DIM}; }}
QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{ border-color: {ACCENT}; }}
#searchField {{ font-size: 15px; padding: 9px 12px; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox::down-arrow {{ image: url("{_ICONS}/chevron-down.svg"); width: 14px; height: 14px; }}
QSpinBox::up-button, QDoubleSpinBox::up-button {{ border: none; width: 20px; background: transparent; subcontrol-position: top right; }}
QSpinBox::down-button, QDoubleSpinBox::down-button {{ border: none; width: 20px; background: transparent; subcontrol-position: bottom right; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url("{_ICONS}/chevron-up.svg"); width: 11px; height: 11px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url("{_ICONS}/chevron-down.svg"); width: 11px; height: 11px; }}
QComboBox QAbstractItemView {{ background: {RAISED}; border: 1px solid {BORDER}; selection-background-color: {ACCENT_DIM}; }}

QTableView, QTreeView, QListView {{ background: {BG}; border: 1px solid {BORDER}; border-radius: 8px;
    alternate-background-color: {SIDEBAR}; gridline-color: {PANEL}; selection-background-color: {ACCENT_DIM}; }}
QListView#cards {{ border: none; }}
QTableView::item, QTreeView::item {{ padding: 4px 6px; border: none; }}
QTableView::item:selected, QTreeView::item:selected {{ background: {ACCENT_DIM}; color: {TEXT}; }}
QHeaderView::section {{ background: {SIDEBAR}; color: {MUTED}; border: none; border-bottom: 1px solid {BORDER}; padding: 7px 6px; }}
QTableCornerButton::section {{ background: {SIDEBAR}; border: none; }}

QTabWidget::pane {{ border: none; border-top: 1px solid {BORDER}; }}
QTabBar::tab {{ background: transparent; color: {MUTED}; padding: 9px 15px; border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: {TEXT}; border-bottom-color: {ACCENT}; }}
QTabBar::tab:hover {{ color: {TEXT}; }}

QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 11px; margin: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 11px; margin: 0; }}
QScrollBar::handle {{ background: {BORDER}; border-radius: 4px; min-height: 32px; min-width: 32px; margin: 2px; }}
QScrollBar::handle:hover {{ background: #35506a; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: none; border: none; width: 0; height: 0; }}

QProgressBar {{ background: {RAISED}; border: none; border-radius: 3px; max-height: 6px; min-height: 6px; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 3px; }}
QMenu {{ background: {RAISED}; border: 1px solid {BORDER}; padding: 5px; }}
QMenu::item {{ padding: 7px 24px 7px 10px; border-radius: 4px; }}
QMenu::item:selected {{ background: {ACCENT_DIM}; }}
QMenu::item:disabled {{ color: #4c6073; }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: 5px 8px; }}
QToolTip {{ background: {RAISED}; color: {TEXT}; border: 1px solid {BORDER}; padding: 5px; }}
QSplitter::handle {{ background: transparent; }}
QCheckBox, QRadioButton {{ spacing: 8px; background: transparent; }}
QCheckBox::indicator {{ width: 15px; height: 15px; border: 1px solid {MUTED}; border-radius: 4px; background: {PANEL}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; image: url("{_ICONS}/check.svg"); }}
QCheckBox::indicator:disabled {{ border-color: {BORDER}; }}
"""


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    palette = QPalette()
    for role, color in ((QPalette.Window, BG), (QPalette.Base, PANEL), (QPalette.AlternateBase, SIDEBAR),
                        (QPalette.Button, RAISED), (QPalette.Text, TEXT), (QPalette.WindowText, TEXT),
                        (QPalette.ButtonText, TEXT), (QPalette.Highlight, ACCENT_DIM),
                        (QPalette.HighlightedText, TEXT), (QPalette.PlaceholderText, MUTED),
                        (QPalette.ToolTipBase, RAISED), (QPalette.ToolTipText, TEXT), (QPalette.Link, ACCENT)):
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(_QSS)


@lru_cache(maxsize=256)
def pixmap(name: str, color: str = TEXT, size: int = 20) -> QPixmap:
    svg = (RESOURCE_DIR / "assets" / "icons" / f"{name}.svg").read_text("utf-8").replace("currentColor", color)
    ratio = 2
    image = QPixmap(size * ratio, size * ratio)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    QSvgRenderer(QByteArray(svg.encode())).render(painter, QRectF(0, 0, size * ratio, size * ratio))
    painter.end()
    image.setDevicePixelRatio(ratio)
    return image


def icon(name: str, color: str = TEXT, active: str | None = None) -> QIcon:
    result = QIcon(pixmap(name, color))
    if active:
        result.addPixmap(pixmap(name, active), QIcon.Normal, QIcon.On)
    result.addPixmap(pixmap(name, "#4c6073"), QIcon.Disabled)
    return result
