"""Installation sur un PC : copie du programme, choix du dossier de la bibliothèque, raccourcis."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from PySide6.QtCore import QFile, QObject, QStandardPaths, QThread, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLineEdit, QMessageBox,
                               QProgressBar, QVBoxLayout, QWidget)

from config.paths import APP_DIR, LIBRARY_NAME, RESOURCE_DIR
from config.version import VERSION
from services import updates
from services.context import JobContext
from ui.styles.theme import apply_theme
from ui.widgets.common import button, label

TITLE = "Fusion Component Manager"


def default_program() -> Path:
    return Path(os.environ["LOCALAPPDATA"]) / "Programs" / "FusionComponentManager"


def installed_library(target: Path) -> str:
    """Bibliothèque d'une installation existante, conservée telle quelle."""
    try:
        return json.loads((target / "config" / "settings.json").read_text("utf-8"))["library_root"]
    except (OSError, ValueError, KeyError):
        return ""


def install(source: Path, target: Path, library: Path, ctx: JobContext | None = None) -> None:
    if target == source or source in target.parents:
        raise updates.UpdateError("Choisis un autre dossier que celui du ZIP extrait")
    if target.exists() and any(target.iterdir()) and not (target / updates.EXECUTABLE).exists():
        raise updates.UpdateError(f"Ce dossier contient déjà autre chose : {target}")
    updates.replace_program(source, target, wait=5, ctx=ctx)
    updates.finish(target / "mise_a_jour")
    settings = target / "config" / "settings.json"
    if not settings.exists():
        settings.parent.mkdir(exist_ok=True)
        settings.write_text(json.dumps({"library_root": str(library)}, indent=2, ensure_ascii=False), "utf-8")


def shortcut(executable: Path, folder: Path) -> None:
    link = folder / f"{TITLE}.lnk"
    link.unlink(missing_ok=True)
    if not QFile.link(str(executable), str(link)):
        raise OSError(f"Raccourci impossible dans {folder}")


class _Copy(QObject):
    progress = Signal(int, int, str)
    ended = Signal(str)

    def __init__(self, target: Path, library: Path):
        super().__init__()
        self.target, self.library = target, library

    def run(self) -> None:
        try:
            install(APP_DIR, self.target, self.library, JobContext(self.progress.emit))
            self.ended.emit("")
        except (updates.UpdateError, OSError) as exc:
            self.ended.emit(str(exc))


class SetupDialog(QDialog):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"Installer {TITLE} {VERSION}")
        self.setMinimumWidth(640)
        self._thread = None
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 18, 20, 18)
        box.setSpacing(14)
        self.intro = label("", wrap=True)
        box.addWidget(self.intro)
        form = QFormLayout()
        self.program = QLineEdit(str(default_program()))
        self.program.textChanged.connect(self._refresh)
        self.library = QLineEdit(str(Path.home() / LIBRARY_NAME))
        form.addRow("Programme", self._row(self.program, "FusionComponentManager"))
        self.library_row = self._row(self.library, LIBRARY_NAME)
        form.addRow("Bibliothèque", self.library_row)
        form.addRow("", label("Les deux collections téléchargées occupent environ 5 Go dans la bibliothèque.", "muted", wrap=True))
        self.desktop = QCheckBox("Raccourci sur le Bureau", checked=True)
        self.menu = QCheckBox("Raccourci dans le menu Démarrer", checked=True)
        form.addRow("", self.desktop)
        form.addRow("", self.menu)
        box.addLayout(form)
        self.bar = QProgressBar()
        self.bar.hide()
        box.addWidget(self.bar)
        buttons = QHBoxLayout()
        buttons.addStretch()
        self.cancel = button("Annuler", slot=self.reject)
        self.ok = button("Installer", slot=self.begin, name="primary")
        buttons.addWidget(self.cancel)
        buttons.addWidget(self.ok)
        box.addLayout(buttons)
        self._refresh()

    def _row(self, field: QLineEdit, name: str) -> QWidget:
        def choose() -> None:
            if folder := QFileDialog.getExistingDirectory(self, "Choisir un dossier"):
                path = Path(folder)
                field.setText(str(path if path.name.lower() == name.lower() else path / name))
        widget = QWidget()
        row = QHBoxLayout(widget)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(field, 1)
        row.addWidget(button("Parcourir", slot=choose))
        return widget

    def _refresh(self) -> None:
        library = installed_library(Path(self.program.text()))
        self.library_row.setEnabled(not library)
        if library:
            self.library.setText(library)
        self.intro.setText("Une version est déjà installée ici : le programme est remplacé, la bibliothèque et les réglages sont conservés."
                           if library else "Le programme est copié sur ce PC. Aucun droit administrateur n'est nécessaire.")
        self.ok.setText("Mettre à jour" if library else "Installer")

    def begin(self) -> None:
        target, library = Path(self.program.text().strip()), Path(self.library.text().strip())
        if not target.is_absolute() or not library.is_absolute():
            QMessageBox.warning(self, TITLE, "Indique des dossiers complets, par exemple C:\\Outils\\FusionComponentManager.")
            return
        for widget in (self.ok, self.cancel, self.program, self.library_row):
            widget.setEnabled(False)
        self.bar.show()
        self._thread, self._copy = QThread(self), _Copy(target, library)
        self._copy.moveToThread(self._thread)
        self._thread.started.connect(self._copy.run)
        self._copy.progress.connect(self._progress)
        self._copy.ended.connect(self._ended)
        self._thread.start()

    def _progress(self, done: int, total: int, _: str) -> None:
        self.bar.setMaximum(total)
        self.bar.setValue(done)

    def _ended(self, error: str) -> None:
        self._thread.quit()
        self._thread.wait()
        target = Path(self.program.text().strip())
        if error:
            QMessageBox.warning(self, TITLE, f"Installation impossible.\n\n{error}")
            for widget in (self.ok, self.cancel, self.program):
                widget.setEnabled(True)
            self._refresh()
            self.bar.hide()
            return
        for box, place in ((self.desktop, QStandardPaths.DesktopLocation), (self.menu, QStandardPaths.ApplicationsLocation)):
            if box.isChecked():
                try:
                    shortcut(target / updates.EXECUTABLE, Path(QStandardPaths.writableLocation(place)))
                except OSError as exc:
                    QMessageBox.warning(self, TITLE, str(exc))
        QMessageBox.information(self, TITLE, "Installation terminée. L'application va s'ouvrir.")
        updates.start_program(target / updates.EXECUTABLE)
        self.accept()

    def reject(self) -> None:
        if not (self._thread and self._thread.isRunning()):
            super().reject()


def run() -> int:
    application = QApplication.instance() or QApplication(sys.argv)
    application.setWindowIcon(QIcon(str(RESOURCE_DIR / "assets" / "icons" / "app.svg")))
    apply_theme(application)
    SetupDialog().exec()
    return 0
