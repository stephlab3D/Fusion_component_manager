"""Téléchargements : suivi, reprise et classement dans la bibliothèque."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt
from PySide6.QtWidgets import QDialog, QFormLayout, QMessageBox, QProgressBar, QTabWidget, QVBoxLayout, QWidget

from online.browser_files import cad_members, recent
from online.downloads import CANCELLED, FAILED, READY, RUNNING, STATE_LABELS, Download
from online.sources import CATALOGS
from ui.dialogs.component_dialogs import category_combo, dialog_buttons
from ui.widgets.common import Page, button, human_size, label
from ui.widgets.list_tab import ListTab

_NAME, _SOURCE, _FORMAT, _SIZE, _PROGRESS, _STATE, _DETAIL = range(7)


class StoreDialog(QDialog):
    def __init__(self, app, items: list[Download], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Classer dans la bibliothèque")
        self.setMinimumWidth(460)
        column = QVBoxLayout(self)
        column.setSpacing(10)
        column.addWidget(label(items[0].name if len(items) == 1 else f"{len(items)} fichiers", "section", wrap=True))
        licenses = sorted({i.license for i in items if i.license})
        column.addWidget(label("Licence : " + " ; ".join(licenses[:3]) + ("…" if len(licenses) > 3 else ""), "muted", wrap=True))
        self.category = category_combo(app.library, "Proposée pour chaque fichier" if len(items) > 1 else "")
        if len(items) == 1:
            proposed = app.library.category_by_folder(items[0].folder)
            self.category.setCurrentIndex(self.category.findData(proposed.id))
        form = QFormLayout()
        form.addRow("Catégorie", self.category)
        column.addLayout(form)
        column.addWidget(dialog_buttons(self, "Classer"))


class DownloadsPage(Page):
    def __init__(self, app):
        super().__init__(app, "Téléchargements")
        self.rows: dict[str, object] = {}
        self.tabs = QTabWidget()
        self.body.addWidget(self.tabs, 1)
        self.list = ListTab([("Nom", 340), ("Source", 120), ("Format", 80), ("Taille", 150), ("Progression", 170),
                             ("État", 110), ("Détail", 380)],
                            "Chaque fichier est contrôlé avant d'être proposé au classement. Rien n'est jamais remplacé.")
        self.store = button("Classer", "import", self.store_selected, "primary")
        self.retry = button("Reprendre", "download", self.retry_selected)
        self.cancel = button("Annuler", "cancel", self.cancel_selected)
        self.page = button("Page d'origine", "link", lambda: app.open_url(self.list.selected()[0].page_url))
        self.remove = button("Retirer de la liste", "delete", self.remove_selected)
        for widget in (self.store, self.retry, self.cancel, self.page, self.remove):
            self.list.actions.addWidget(widget)
        self.list.tree.itemSelectionChanged.connect(self._update_buttons)
        self.list.tree.itemDoubleClicked.connect(lambda row: self._open(row.data(0, Qt.UserRole)))
        self.tabs.addTab(self.list, "Téléchargements")

        self.folder = Path(QStandardPaths.writableLocation(QStandardPaths.DownloadLocation))
        self.browser = ListTab([("Fichier", 460), ("Contenu", 200), ("Taille", 110), ("Date", 160)],
                               f"Fichiers CAO et archives ZIP des 7 derniers jours dans {self.folder}. "
                               "Les originaux restent en place.")
        self.browser.add_button("Actualiser", "scan", self.list_browser_files)
        self.browser.add_button("Importer la sélection", "import", self.import_selected, "primary")
        self.tabs.addTab(self.browser, "Depuis ton navigateur")
        self.tabs.currentChanged.connect(lambda index: self.list_browser_files() if index == 1 else None)
        app.download_changed.connect(self._changed)

    # --- téléchargements intégrés -------------------------------------------
    def reload(self) -> None:
        selected = {i.id for i in self.list.selected()}
        self.list.tree.clear()
        self.rows = {}
        for item in sorted(self.app.downloads.items.values(), key=lambda i: -i.created):
            row = self.rows[item.id] = self.list.add(["", "", "", "", "", "", ""], item)
            holder = QWidget()               # centre la barre dans la hauteur de la ligne
            box = QVBoxLayout(holder)
            box.setContentsMargins(0, 0, 12, 0)
            box.addWidget(QProgressBar(textVisible=False), 0, Qt.AlignVCenter)
            self.list.tree.setItemWidget(row, _PROGRESS, holder)
            self._fill(item)
            row.setSelected(item.id in selected)
        self._update_buttons()
        if self.tabs.currentIndex() == 1:
            self.list_browser_files()

    def _changed(self, item: Download) -> None:
        if item.state == READY:
            self.app.message.emit(f"« {item.name} » téléchargé et contrôlé, prêt à classer", "info")
        elif item.state == FAILED:
            self.app.message.emit(f"« {item.name} » : {item.detail}", "error")
        if item.id in self.rows:
            self._fill(item)
            self._update_buttons()
        else:
            self.invalidate()

    def _fill(self, item: Download) -> None:
        row = self.rows[item.id]
        size = human_size(item.total) if item.total else ""
        if item.state == RUNNING and item.total:
            size = f"{human_size(item.received)} / {size}"
        for column, text in ((_NAME, item.name), (_SOURCE, CATALOGS[item.source].label), (_FORMAT, item.format),
                             (_SIZE, size), (_STATE, STATE_LABELS[item.state]), (_DETAIL, item.detail)):
            row.setText(column, text)
            row.setToolTip(column, text)
        bar = self.list.tree.itemWidget(row, _PROGRESS).findChild(QProgressBar)
        if item.state == RUNNING and not item.total:
            bar.setRange(0, 0)               # taille inconnue : pas de pourcentage inventé
        else:
            bar.setRange(0, 1000)
            bar.setValue(round(1000 * item.received / item.total) if item.total else 0)

    def _update_buttons(self) -> None:
        items = self.list.selected()
        self.store.setEnabled(any(i.state == READY for i in items))
        self.retry.setEnabled(any(i.state in (CANCELLED, FAILED) for i in items))
        self.cancel.setEnabled(any(i.active for i in items))
        self.page.setEnabled(len(items) == 1)
        self.remove.setEnabled(any(not i.active for i in items))

    def store_selected(self) -> None:
        items = [i for i in self.list.selected() if i.state == READY]
        dialog = StoreDialog(self.app, items, self)
        if dialog.exec():
            self.app.store_downloads(items, dialog.category.currentData())

    def retry_selected(self) -> None:
        for item in self.list.selected():
            self.app.downloads.retry(item)

    def cancel_selected(self) -> None:
        for item in self.list.selected():
            self.app.downloads.cancel(item)

    def remove_selected(self) -> None:
        items = [i for i in self.list.selected() if not i.active]
        unstored = [i for i in items if i.state == READY]
        if unstored and QMessageBox.question(
                self, "Retirer de la liste", f"{len(unstored)} fichier(s) téléchargé(s) n'ont pas été classés.\n"
                "Leur copie temporaire sera supprimée définitivement. Continuer ?") != QMessageBox.Yes:
            return
        for item in items:
            self.app.attempt(self.app.downloads.forget, item)
        self.reload()

    def _open(self, item: Download) -> None:
        if item.state == READY:
            self.store_selected()
        elif item.component_id and self.app.library.repo.get(item.component_id):
            self.app.show_component.emit(item.component_id, [])

    # --- fichiers du navigateur ---------------------------------------------
    def list_browser_files(self) -> None:
        self.browser.tree.clear()
        for path in recent(self.folder):
            stat = path.stat()
            content = f"{len(cad_members(path))} fichier(s) CAO" if path.suffix.lower() == ".zip" else path.suffix[1:].upper()
            self.browser.add([path.name, content, human_size(stat.st_size),
                              f"{datetime.fromtimestamp(stat.st_mtime):%d/%m/%Y %H:%M}"], path)

    def import_selected(self) -> None:
        if paths := self.browser.selected():
            self.app.import_browser_files(paths)
