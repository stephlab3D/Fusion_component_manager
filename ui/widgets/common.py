"""Petits éléments d'interface réutilisés."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QToolButton, QVBoxLayout, QWidget

from ui.styles import theme


def label(text: str = "", name: str = "", wrap: bool = False) -> QLabel:
    result = QLabel(text)
    result.setObjectName(name)
    result.setWordWrap(wrap)
    result.setIndent(0)
    return result


def button(text: str, icon: str = "", slot=None, name: str = "", tip: str = "") -> QPushButton:
    result = QPushButton(text)
    result.setObjectName(name)
    if icon:
        result.setIcon(theme.icon(icon, "#04141b" if name == "primary" else theme.TEXT))
    if slot:
        result.clicked.connect(lambda: slot())
    if tip:
        result.setToolTip(tip)
    result.setCursor(Qt.PointingHandCursor)
    return result


def tool(icon: str, tip: str, slot=None, checkable: bool = False) -> QToolButton:
    result = QToolButton()
    result.setIcon(theme.icon(icon, theme.TEXT, theme.ACCENT if checkable else None))
    result.setIconSize(QSize(20, 20))
    result.setToolTip(tip)
    result.setAccessibleName(tip)
    result.setCheckable(checkable)
    if slot:
        (result.toggled if checkable else result.clicked).connect(slot if checkable else lambda: slot())
    return result


def panel(layout_type=QVBoxLayout, margin: int = 14) -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName("panel")
    layout = layout_type(frame)
    layout.setContentsMargins(margin, margin, margin, margin)
    return frame, layout


def human_size(size: float) -> str:
    for unit in ("o", "Ko", "Mo", "Go"):
        if size < 1024 or unit == "Go":
            return f"{size:.0f} {unit}" if unit == "o" else f"{size:.1f} {unit}".replace(".", ",")
        size /= 1024


def human_count(value: int) -> str:
    return f"{value:,}".replace(",", " ")


class Page(QWidget):
    """Page du menu : ne se recharge que si elle est visible."""
    def __init__(self, app, title: str):
        super().__init__()
        self.setObjectName("page")
        self.setAttribute(Qt.WA_StyledBackground)
        self.app = app
        self._stale = True
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(22, 18, 22, 14)
        self.body.setSpacing(12)
        self.header = QHBoxLayout()
        self.header.addWidget(label(title, "title"))
        self.header.addStretch()
        self.body.addLayout(self.header)
        app.library_changed.connect(self.invalidate)

    def invalidate(self) -> None:
        self._stale = True
        if self.isVisible():
            self._reload()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._stale:
            self._reload()

    def _reload(self) -> None:
        self._stale = False
        self.reload()

    def reload(self) -> None:
        """À redéfinir : relit les données."""


class JobRow(QWidget):
    def __init__(self, job):
        super().__init__()
        self.job = job
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 5, 10, 5)
        row.addWidget(label(job.label))
        self.detail = label("", "muted")
        self.detail.setMinimumWidth(60)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setRange(0, 0)
        self.bar.setFixedWidth(240)
        self.cancel = tool("cancel", "Annuler", self._cancel)
        row.addWidget(self.detail, 1)
        row.addWidget(self.bar)
        row.addWidget(self.cancel)
        job.progress.connect(self.update_progress, Qt.QueuedConnection)

    def update_progress(self, done: int, total: int, message: str) -> None:
        self.bar.setRange(0, total)
        self.bar.setValue(done)
        text = f"{human_count(done)} / {human_count(total)}   {message}" if total else message
        self.detail.setText(self.detail.fontMetrics().elidedText(text, Qt.ElideMiddle, max(60, self.detail.width())))

    def _cancel(self) -> None:
        self.cancel.setEnabled(False)
        self.detail.setText("Annulation…")
        self.job.cancel()


class StatusArea(QFrame):
    """Bas de fenêtre : tâches en cours et dernier message."""
    def __init__(self, app):
        super().__init__()
        self.setObjectName("sidebar")
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(0, 0, 0, 0)
        self.column.setSpacing(0)
        self.text = label("", "muted")
        self.text.setContentsMargins(14, 7, 14, 7)
        self.text.hide()
        self.column.addWidget(self.text)
        self.timer = QTimer(self, singleShot=True, interval=12000)
        self.timer.timeout.connect(self.text.hide)
        self._jobs = app.jobs
        app.jobs.started.connect(self.add_job)
        app.message.connect(self.show_message)

    def add_job(self, job) -> None:
        row = JobRow(job)
        self.column.addWidget(row)
        job.ended.connect(row.deleteLater, Qt.QueuedConnection)

    def show_message(self, text: str, level: str) -> None:
        color = {"warning": theme.WARN, "error": theme.DANGER}.get(level, theme.TEXT)
        self.text.setStyleSheet(f"color: {color};")
        self.text.setText(text)
        self.text.show()
        self.timer.start()
