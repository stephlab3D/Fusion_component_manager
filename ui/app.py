"""État partagé par toutes les pages et actions communes."""
from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QMessageBox, QWidget

from collection.collector import Collector
from collection.domains import DOMAINS
from config.settings import Settings
from integrations.fusion360 import launcher
from models.component import Component
from online.browser_files import extract, remove_extracted
from online.downloads import DownloadManager
from online.service import OnlineService
from services.conversion import ConversionPool
from services.library import Library, LibraryError, Report
from services.previews import build_previews, prune_cache
from ui.jobs import JobManager
from ui.updates import Updater

log = logging.getLogger(__name__)


class App(QObject):
    library_changed = Signal()               # composants ajoutés, retirés ou déplacés
    components_updated = Signal(list)        # fiches modifiées (miniatures, dimensions…)
    message = Signal(str, str)               # texte, niveau (info, warning, error)
    show_component = Signal(int, list)       # composant à afficher en 3D, liste de navigation
    navigate = Signal(str)
    download_changed = Signal(object)        # téléchargement modifié

    def __init__(self, settings: Settings, library: Library):
        super().__init__()
        self.settings = settings
        self.library = library
        self.jobs = JobManager(self)
        self.jobs.failed.connect(lambda label, error: self.message.emit(f"{label} : {error}", "error"))
        self.pool = ConversionPool(settings.workers, settings.conversion_timeout)
        self.viewer_pool = ConversionPool(1, settings.conversion_timeout)
        self.online = OnlineService(library.paths.catalogs)
        self.downloads = DownloadManager(library, lambda item: self.jobs.post(self.download_changed.emit, item))
        self.collections = {domain.key: Collector(library, self.pool, domain) for domain in DOMAINS}
        self.window: QWidget | None = None
        self.updater = Updater(self)
        self._preview_job = None
        self._scan_job = None
        self._fusion_timer = QTimer(self, interval=2000)
        self._fusion_timer.timeout.connect(self._check_fusion_export)

    # --- opérations longues -------------------------------------------------
    def start(self) -> None:
        """Premières tâches de fond après ouverture de la fenêtre."""
        self.jobs.run("Sauvegarde de la base", lambda ctx: self.library.backup(self.settings.backup_keep), visible=False)
        self.jobs.run("Nettoyage du cache", lambda ctx: prune_cache(
            self.library.paths.cache, self.settings.cache_limit_mb), visible=False)
        self.jobs.run("Fichiers temporaires", lambda ctx: remove_extracted(self.library.paths.downloads), visible=False)
        if self.settings.scan_on_start:
            self.scan(quiet=True)
        else:
            self.build_previews()
        self._fusion_timer.start()
        self.updater.start()

    def _check_fusion_export(self) -> None:
        """Le module Fusion signale un export par un fichier : on indexe alors la bibliothèque."""
        request = self.library.paths.scan_request
        if self._scan_job in self.jobs.active or not request.exists():
            return
        try:
            request.unlink()
        except OSError:
            return                           # réessayé au prochain passage
        self.scan(quiet=True)

    def scan(self, quiet: bool = False) -> None:
        if self._scan_job in self.jobs.active:
            self.message.emit("Un scan est déjà en cours", "info")
            return
        watched = [Path(p) for p in self.settings.watched_folders]

        def done(report: Report) -> None:
            self.library_changed.emit()
            if not quiet or report.added or report.missing:
                self.message.emit(self._scan_summary(report), "warning" if report.errors else "info")
            self.build_previews()

        self._scan_job = self.jobs.run("Scan des dossiers", lambda ctx: self.library.scan(watched, ctx), done)

    @staticmethod
    def _scan_summary(report: Report) -> str:
        parts = [(len(report.added), "nouveau(x)"), (report.updated, "modifié(s)"), (report.relocated, "déplacé(s)"),
                 (report.restored, "retrouvé(s)"), (report.missing, "manquant(s)"), (len(report.errors), "erreur(s)")]
        text = ", ".join(f"{n} {label}" for n, label in parts if n) or "aucun changement"
        return f"Scan {'interrompu' if report.cancelled else 'terminé'} : {text}"

    def build_previews(self, ids: list[int] | None = None, force: bool = False) -> None:
        if not (self.settings.auto_thumbnails or force) or self._preview_job in self.jobs.active:
            return
        if ids is None and not self.library.repo.stats()["pending"]:
            return

        def done(result: dict) -> None:
            self.library_changed.emit()
            if result["failed"]:
                self.message.emit(f"{result['failed']} fichier(s) sans aperçu : voir Gestion des fichiers", "warning")
            # Des fichiers ont pu arriver pendant le traitement.
            if not result["cancelled"] and self.library.repo.stats()["pending"]:
                self.jobs.post(self.build_previews)

        self._preview_job = self.jobs.run(
            "Miniatures et dimensions",
            lambda ctx: build_previews(self.library, self.pool, ctx, ids,
                                       lambda changed: self.jobs.post(self.components_updated.emit, changed)), done)

    def import_paths(self, paths: list[Path], category_id: int | None, on_report) -> None:
        def done(report: Report) -> None:
            self.library_changed.emit()
            self.build_previews()
            on_report(report)
        self.jobs.run("Import", lambda ctx: self.library.import_files(paths, ctx, category_id), done)

    def store_downloads(self, items: list, category_id: int | None) -> None:
        """Range des téléchargements contrôlés ; sans catégorie, chacun va dans celle qui lui est proposée."""
        def work(ctx):
            added, errors = [], []
            for done, item in enumerate(items):
                ctx.check()
                ctx.progress(done, len(items), item.name)
                try:
                    if component_id := self.downloads.store(item, category_id):
                        added.append(component_id)
                except (LibraryError, OSError) as exc:
                    log.warning("Classement impossible : %s", item.name, exc_info=True)
                    errors.append(f"{item.name} : {exc}")
            return added, errors

        def done(result) -> None:
            added, errors = result
            if added:
                self.library_changed.emit()
                self.build_previews()
                self.message.emit(f"{len(added)} composant(s) ajouté(s) à la bibliothèque", "info")
            if errors:
                QMessageBox.warning(self.window, "Classement impossible", "\n".join(errors))
        self.jobs.run("Classement", work, done)

    def import_browser_files(self, paths: list[Path]) -> None:
        """Importe des fichiers récupérés avec le navigateur ; les archives ZIP sont d'abord extraites."""
        def work(ctx):
            result = []
            for path in paths:
                ctx.check()
                result += extract(path, self.library.paths.downloads) if path.suffix.lower() == ".zip" else [path]
            return result
        self.jobs.run("Lecture des archives", work, lambda files: self.window.import_paths(files))

    def watch_folders(self, folders: list[Path]) -> None:
        known = {p.lower() for p in self.settings.watched_folders}
        self.settings.watched_folders += [str(f) for f in folders if str(f).lower() not in known]
        self.settings.save()
        self.scan()

    # --- actions sur un composant -------------------------------------------
    def attempt(self, action, *args, **kwargs) -> bool:
        """Exécute une action courte ; une erreur est montrée, jamais avalée."""
        try:
            action(*args, **kwargs)
            return True
        except (LibraryError, OSError, launcher.FusionNotFound) as exc:
            log.warning("Action refusée : %s", exc)
            QMessageBox.warning(self.window, "Action impossible", str(exc))
            return False

    def open_in_fusion(self, item: Component) -> None:
        if self.attempt(launcher.open_in_fusion, item.file, self.settings.fusion_path):
            self.library.repo.log("fusion", f"Ouverture : {item.path}")
            self.message.emit(f"« {item.name} » envoyé à Fusion 360 (le premier démarrage peut prendre une minute)", "info")

    def reveal(self, item: Component) -> None:
        self.attempt(launcher.reveal, item.file)

    def copy_path(self, item: Component) -> None:
        QGuiApplication.clipboard().setText(item.path)
        self.message.emit("Chemin copié", "info")

    @staticmethod
    def open_url(url: str) -> None:
        QDesktopServices.openUrl(QUrl(url))

    def shutdown(self) -> None:
        self._fusion_timer.stop()
        self.downloads.close()
        self.jobs.shutdown()
        self.viewer_pool.close()
        self.pool.close()
        self.library.close()
        self.settings.save()
