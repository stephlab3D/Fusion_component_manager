"""Fenêtre principale : menu latéral, pages, dépôt de fichiers."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtWidgets import (QButtonGroup, QFileDialog, QHBoxLayout, QMainWindow, QMenu, QPushButton, QStackedWidget,
                               QVBoxLayout, QWidget)

from config.version import VERSION
from models.categories import ELECTRONIC, MECHANICAL
from models.component import SUPPORTED_FORMATS
from ui.dialogs.component_dialogs import FILE_FILTER, ImportDialog, show_report
from ui.styles import theme
from ui.widgets.common import StatusArea, button, label
from ui.windows.browser_page import BrowserPage
from ui.windows.collection_page import CollectionPage
from ui.windows.dashboard_page import DashboardPage
from ui.windows.downloads_page import DownloadsPage
from ui.windows.files_page import FilesPage
from ui.windows.online_page import OnlinePage
from ui.windows.settings_page import SettingsPage
from ui.windows.viewer_page import ViewerPage


class MainWindow(QMainWindow):
    def __init__(self, app):
        super().__init__()
        self.app = app
        app.window = self
        self.setWindowTitle(f"Fusion Component Manager {VERSION}")
        self.setMinimumSize(1080, 680)
        self.resize(1480, 900)
        self.setAcceptDrops(True)
        if app.settings.window_geometry:
            self.restoreGeometry(QByteArray.fromBase64(app.settings.window_geometry.encode()))

        central = QWidget()
        self.setCentralWidget(central)
        row = QHBoxLayout(central)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        sidebar = QWidget(objectName="sidebar")
        sidebar.setAttribute(Qt.WA_StyledBackground)
        sidebar.setFixedWidth(232)
        self.menu = QVBoxLayout(sidebar)
        self.menu.setContentsMargins(0, 18, 0, 12)
        self.menu.setSpacing(1)
        brand = label("FUSION\nCOMPONENT MANAGER", "brand")
        brand.setContentsMargins(16, 0, 0, 16)
        self.menu.addWidget(brand)
        row.addWidget(sidebar)
        main = QVBoxLayout()
        main.setSpacing(0)
        self.stack = QStackedWidget()
        main.addWidget(self.stack, 1)
        main.addWidget(StatusArea(app))
        row.addLayout(main, 1)

        self.pages, self.buttons = {}, {}
        self.group = QButtonGroup(self)
        self.files = FilesPage(app)
        self.viewer = ViewerPage(app)
        for key, title, icon, page in (
                ("dashboard", "Tableau de bord", "dashboard", DashboardPage(app)),
                ("all", "Tous les composants", "components", BrowserPage(app, "Tous les composants")),
                ("mechanical", "Bibliothèque mécanique", "mechanical", BrowserPage(app, "Bibliothèque mécanique", MECHANICAL)),
                ("collection", "Collection mécanique", "ruler", CollectionPage(app, "mecanique")),
                ("electronic", "Bibliothèque électronique", "electronic", BrowserPage(app, "Bibliothèque électronique", ELECTRONIC)),
                ("collection_electronic", "Collection électronique", "ruler", CollectionPage(app, "electronique")),
                ("search", "Recherche avancée", "search", BrowserPage(app, "Recherche avancée", advanced=True)),
                ("viewer", "Visualiseur 3D", "viewer", self.viewer),
                ("online", "Sources en ligne", "online", OnlinePage(app)),
                ("downloads", "Téléchargements", "download", DownloadsPage(app)),
                ("files", "Gestion des fichiers", "files", self.files),
                ("settings", "Paramètres", "settings", SettingsPage(app))):
            self._add_page(key, title, icon, page)
        self.menu.addStretch()
        self.update_button = button("", "download", app.updater.propose, "primary")
        self.update_button.hide()
        holder = QHBoxLayout()
        holder.setContentsMargins(12, 0, 12, 4)
        holder.addWidget(self.update_button)
        self.menu.addLayout(holder)
        app.updater.available.connect(self._show_update)
        app.navigate.connect(self.go)
        app.show_component.connect(self._show_component)
        self.go("dashboard")

    def _add_page(self, key: str, title: str, icon: str, page: QWidget) -> None:
        entry = QPushButton(title, objectName="nav", checkable=True)
        entry.setIcon(theme.icon(icon, theme.MUTED, theme.ACCENT))
        entry.setIconSize(QSize(19, 19))
        entry.setCursor(Qt.PointingHandCursor)
        entry.clicked.connect(lambda: self.go(key))
        self.group.addButton(entry)
        self.menu.addWidget(entry)
        self.stack.addWidget(page)
        self.pages[key], self.buttons[key] = page, entry

    def go(self, target: str) -> None:
        """`files:missing` ouvre directement un onglet de la page."""
        key, _, tab = target.partition(":")
        self.buttons[key].setChecked(True)
        self.stack.setCurrentWidget(self.pages[key])
        if tab:
            self.pages[key].show_tab(tab)

    def _show_update(self, version: str) -> None:
        self.update_button.setText(f"Mise à jour {version}")
        self.update_button.show()

    def search_library(self, text: str) -> None:
        self.go("all")
        self.pages["all"].field.setText(text)

    def _show_component(self, component_id: int, ids: list[int]) -> None:
        self.go("viewer")
        self.viewer.show_component(component_id, ids)

    # --- import -------------------------------------------------------------
    def choose_import(self) -> None:
        menu = QMenu(self)
        menu.addAction(theme.icon("files"), "Des fichiers…", self._choose_files)
        menu.addAction(theme.icon("folder"), "Un dossier…", self._choose_folder)
        menu.exec(self.cursor().pos())

    def _choose_files(self) -> None:
        names, _ = QFileDialog.getOpenFileNames(self, "Importer des composants", "", FILE_FILTER)
        self.import_paths([Path(n) for n in names])

    def _choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Importer un dossier")
        if folder:
            self.import_paths([Path(folder)])

    def import_paths(self, paths: list[Path]) -> None:
        if not paths:
            return
        dialog = ImportDialog(self.app.library, paths, self)
        if not dialog.exec():
            return
        if dialog.link.isChecked():
            self.app.watch_folders(dialog.folders)
        else:
            self.app.import_paths(paths, dialog.category.currentData(), lambda report: show_report(self, report))

    @staticmethod
    def _dropped(event) -> list[Path]:
        paths = [Path(u.toLocalFile()) for u in event.mimeData().urls() if u.isLocalFile()]
        return [p for p in paths if p.is_dir() or p.suffix.lower() in SUPPORTED_FORMATS]

    def dragEnterEvent(self, event) -> None:
        if self._dropped(event):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        paths = self._dropped(event)
        event.setDropAction(Qt.CopyAction)
        event.accept()
        self.app.jobs.post(self.import_paths, paths)   # libère l'Explorateur avant d'ouvrir la boîte

    def closeEvent(self, event) -> None:
        self.app.settings.window_geometry = bytes(self.saveGeometry().toBase64()).decode()
        self.viewer.viewer.shutdown()
        self.hide()
        self.app.shutdown()
        event.accept()
