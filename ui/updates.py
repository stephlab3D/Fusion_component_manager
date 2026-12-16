"""Mise à jour depuis l'interface : recherche au démarrage, accord de l'utilisateur, installation et redémarrage."""
from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QFileDialog, QMessageBox

from config.paths import FROZEN
from config.version import UPDATE_SOURCE, VERSION
from integrations.fusion360 import installer
from online.http import OnlineError
from services import updates

log = logging.getLogger(__name__)


class Updater(QObject):
    available = Signal(str)                  # numéro de la version trouvée
    state = Signal(str)                      # phrase affichée dans les paramètres

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.release: updates.Release | None = None
        self._job = None

    @property
    def source(self) -> str:
        return self.app.settings.update_source or UPDATE_SOURCE

    def start(self) -> None:
        if FROZEN:
            self.app.jobs.run("Fin de mise à jour", lambda ctx: updates.finish(), self._finished, visible=False)
        if self.app.settings.check_updates and self.source:
            self.check(quiet=True)

    def _finished(self, result: dict | None) -> None:
        if not result:
            return
        if not result["ok"]:
            QMessageBox.warning(self.app.window, "Mise à jour", f"La mise à jour n'a pas été faite, l'ancienne version reste en place.\n\n{result['error']}")
            return
        text = f"Version {VERSION} installée"
        if installer.status(self.app.library.paths.root) == "obsolete":
            text += ". Mets aussi à jour le module Fusion dans Paramètres"
        self.app.message.emit(text, "info")

    # --- recherche ------------------------------------------------------------
    def check(self, quiet: bool = False) -> None:
        if not self.source:
            QMessageBox.information(self.app.window, "Mises à jour", "Aucun emplacement de mise à jour n'est indiqué.\n\n"
                                    "Donne un dossier ou une adresse https, ou utilise « Depuis un ZIP ».")
            return
        source = self.source

        def work(ctx):
            try:
                return updates.latest(source), ""
            except (updates.UpdateError, OnlineError) as exc:
                log.warning("Recherche de mise à jour : %s", exc)
                return None, str(exc)

        def done(result) -> None:
            release, error = result
            if error:
                self.state.emit(f"Version {VERSION}. Recherche impossible : {error}")
                if not quiet:
                    QMessageBox.warning(self.app.window, "Mises à jour", error)
            elif updates.is_newer(release.version):
                self.release = release
                self.state.emit(f"Version {VERSION}. La version {release.version} est disponible.")
                self.available.emit(release.version)
                if not quiet:
                    self.propose()
            else:
                self.state.emit(f"Version {VERSION}, à jour.")
        self.app.jobs.run("Recherche de mise à jour", work, done, visible=not quiet)

    # --- installation ---------------------------------------------------------
    def _allowed(self) -> bool:
        if self._job in self.app.jobs.active:
            self.app.message.emit("Une mise à jour est déjà en préparation", "info")
            return False
        if not FROZEN:
            QMessageBox.information(self.app.window, "Mises à jour", "La version source se met à jour avec ses fichiers. "
                                    "Cette fonction remplace l'exécutable.")
        return FROZEN

    def propose(self) -> None:
        release = self.release
        if not release or not self._allowed():
            return
        notes = f"\n\n{release.notes}" if release.notes else ""
        if QMessageBox.question(self.app.window, "Mise à jour", f"Installer la version {release.version} ? Tu as la {VERSION}.{notes}\n\n"
                                "Ta bibliothèque et tes réglages sont conservés.") == QMessageBox.Yes:
            self._install(lambda ctx: updates.fetch(release, updates.WORK_DIR, ctx))

    def choose_archive(self) -> None:
        if not self._allowed():
            return
        name, _ = QFileDialog.getOpenFileName(self.app.window, "Mise à jour", "", "Livraison (FusionComponentManager*.zip)")
        if name:
            self._install(lambda ctx: Path(name))

    def _install(self, get_archive) -> None:
        def work(ctx):
            program, version = updates.prepare(get_archive(ctx), ctx)
            self.app.library.backup(self.app.settings.backup_keep, "avant-maj")
            return program, version

        def done(result) -> None:
            program, version = result
            if QMessageBox.question(self.app.window, "Mise à jour", f"La version {version} est prête et a réussi son essai.\n\n"
                                    "Redémarrer maintenant ? Les opérations en cours seront arrêtées.") != QMessageBox.Yes:
                self.app.message.emit("Mise à jour abandonnée, rien n'a été changé", "info")
                return
            if self.app.attempt(updates.launch_replacement, program):
                self.app.window.close()
        self._job = self.app.jobs.run("Mise à jour", work, done)
