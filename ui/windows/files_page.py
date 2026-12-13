"""Gestion des fichiers : catégories, dossiers surveillés, anomalies, journal, sauvegardes."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QFileDialog, QHBoxLayout, QHeaderView, QMessageBox, QTabWidget,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from database.backup import list_backups, verify
from models.categories import MECHANICAL
from models.component import PREVIEW_FAILED, STATUS_MISSING
from ui.dialogs.component_dialogs import DOMAINS, FILE_FILTER, CategoryDialog, confirm_removal
from ui.styles import theme
from ui.widgets.common import Page, button, human_count, human_size, label

_DOMAIN_LABELS = {value: text for text, value in DOMAINS}


class ListTab(QWidget):
    """Liste avec une ligne d'explication et des boutons agissant sur la sélection."""
    def __init__(self, columns: list[tuple[str, int]], hint: str):
        super().__init__()
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 12, 0, 0)
        self.actions = QHBoxLayout()
        self.hint = label(hint, "muted", wrap=True)
        self.actions.addWidget(self.hint, 1)
        column.addLayout(self.actions)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([c[0] for c in columns])
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(True)
        self.tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
        for index, (_, width) in enumerate(columns):
            self.tree.setColumnWidth(index, width)
        self.tree.header().setSectionResizeMode(QHeaderView.Interactive)
        column.addWidget(self.tree, 1)

    def add_button(self, *args, **kwargs) -> None:
        self.actions.addWidget(button(*args, **kwargs))

    def add(self, values: list[str], data=None, parent=None) -> QTreeWidgetItem:
        item = QTreeWidgetItem(parent or self.tree, [str(v) for v in values])
        item.setData(0, Qt.UserRole, data)
        for index, value in enumerate(values):
            item.setToolTip(index, str(value))
        return item

    def selected(self) -> list:
        return [d for i in self.tree.selectedItems() if (d := i.data(0, Qt.UserRole)) is not None]


class FilesPage(Page):
    def __init__(self, app):
        super().__init__(app, "Gestion des fichiers")
        self.header.addWidget(button("Scanner maintenant", "scan", lambda: app.scan(), "primary"))
        self.tabs = QTabWidget()
        self.body.addWidget(self.tabs, 1)

        self.categories = ListTab([("Catégorie", 280), ("Bibliothèque", 130), ("Composants", 110), ("Dossier", 320)],
                                  "Une catégorie ne peut être supprimée que vide.")
        self.categories.add_button("Créer", "add", self.create_category)
        self.categories.add_button("Modifier", "edit", self.edit_category)
        self.categories.add_button("Supprimer", "delete", self.delete_category, "danger")
        self.categories.tree.doubleClicked.connect(lambda _: self.edit_category())

        self.folders = ListTab([("Dossier surveillé", 620), ("Composants", 110), ("État", 130)],
                               "Ces dossiers sont indexés sur place : leurs fichiers ne sont ni copiés, ni déplacés, ni renommés.")
        self.folders.add_button("Ajouter", "add", self.add_folder)
        self.folders.add_button("Ne plus surveiller", "cancel", self.remove_folder)

        self.duplicates = ListTab([("Composant", 380), ("Rangement", 150), ("Taille", 90), ("Fichier", 620)],
                                  "Fichiers au contenu strictement identique. Rien n'est supprimé sans ton accord.")
        self.duplicates.tree.setRootIsDecorated(True)
        self.duplicates.add_button("Ouvrir le dossier", "folder", lambda: self._reveal(self.duplicates))
        self.duplicates.add_button("Supprimer la sélection", "delete", lambda: self._remove(self.duplicates), "danger")

        self.missing = ListTab([("Composant", 300), ("Dernier emplacement connu", 800)],
                               "Rattache la fiche au fichier s'il a été déplacé, ou retire-la.")
        self.missing.add_button("Localiser", "search", self.relink)
        self.missing.add_button("Retirer la fiche", "delete", lambda: self._remove(self.missing), "danger")

        self.failed = ListTab([("Composant", 300), ("Raison", 380), ("Fichier", 620)],
                              "Le fichier est conservé, mais le moteur 3D n'a pas pu le lire.")
        self.failed.add_button("Ouvrir le dossier", "folder", lambda: self._reveal(self.failed))
        self.failed.add_button("Réessayer", "scan", self.retry)

        self.backups = ListTab([("Date", 180), ("Type", 170), ("Composants", 110), ("Taille", 100), ("Fichier", 420)],
                               "La base est sauvegardée à chaque démarrage. Les fichiers CAO ne sont pas inclus.")
        self.backups.add_button("Sauvegarder", "add", self.create_backup)
        self.backups.add_button("Restaurer", "scan", self.restore_backup)

        self.journal = ListTab([("Date", 170), ("Action", 140), ("Détail", 900)], "500 dernières opérations.")
        for tab, title in ((self.categories, "Catégories"), (self.folders, "Dossiers surveillés"),
                           (self.duplicates, "Doublons"), (self.missing, "Fichiers manquants"),
                           (self.failed, "Aperçus en échec"), (self.backups, "Sauvegardes"), (self.journal, "Journal")):
            self.tabs.addTab(tab, title)
        self.tabs.currentChanged.connect(lambda _: self.reload())

    def show_tab(self, name: str) -> None:
        self.tabs.setCurrentWidget(getattr(self, name))

    # --- lecture ------------------------------------------------------------
    def reload(self) -> None:
        tab = self.tabs.currentWidget()
        tab.tree.clear()
        repo = self.app.library.repo
        if tab is self.categories:
            for c in repo.categories():
                tab.add([c.label, _DOMAIN_LABELS[c.domain], human_count(c.count), c.folder], c)
        elif tab is self.folders:
            for folder in self.app.settings.watched_folders:
                prefix = folder.rstrip("\\") + "\\"
                count = len(repo.select_ids("c.linked = 1 AND lower(substr(c.path, 1, ?)) = lower(?)", (len(prefix), prefix)))
                tab.add([folder, human_count(count), "Accessible" if Path(folder).is_dir() else "Inaccessible"], folder)
        elif tab is self.duplicates:
            for group in repo.duplicates():
                parent = tab.add([f"{group[0].name}  ({len(group)} exemplaires)", "", human_size(group[0].size), ""])
                for item in group:
                    tab.add([item.name, "Sur place" if item.linked else "Bibliothèque", human_size(item.size), item.path], item, parent)
            tab.tree.expandAll()
        elif tab is self.missing:
            for item in repo.select("c.status = ?", (STATUS_MISSING,)):
                tab.add([item.name, item.path], item)
        elif tab is self.failed:
            for item in repo.select("c.preview_state = ?", (PREVIEW_FAILED,)):
                tab.add([item.name, item.preview_error, item.path], item)
        elif tab is self.backups:
            self._list_backups(tab)
        elif tab is self.journal:
            for entry in repo.journal():
                row = tab.add([entry["at"].replace("T", " "), entry["action"], entry["detail"]])
                if entry["level"] != "info":
                    row.setForeground(1, theme.QColor(theme.WARN))

    def _list_backups(self, tab: ListTab) -> None:
        for path in list_backups(self.app.library.paths.backups):
            _, day, hour, _, tag = path.stem.split("_", 4)
            try:
                count = human_count(verify(path))
            except Exception as exc:         # sauvegarde abîmée : montrée comme telle
                count = f"Illisible ({exc})"
            tab.add([f"{datetime.strptime(day + hour, '%Y%m%d%H%M%S'):%d/%m/%Y %H:%M:%S}", tag, count,
                     human_size(path.stat().st_size), path.name], path)

    # --- catégories ---------------------------------------------------------
    def create_category(self) -> None:
        dialog = CategoryDialog("", MECHANICAL, self)
        if dialog.exec():
            self.app.attempt(self.app.library.create_category, dialog.name.text(), dialog.domain.currentData())
            self.app.library_changed.emit()

    def edit_category(self) -> None:
        selected = self.categories.selected()
        if len(selected) != 1:
            return
        dialog = CategoryDialog(selected[0].label, selected[0].domain, self)
        if dialog.exec():
            self.app.attempt(self.app.library.update_category, selected[0].id, dialog.name.text(), dialog.domain.currentData())
            self.app.library_changed.emit()

    def delete_category(self) -> None:
        selected = self.categories.selected()
        if len(selected) == 1 and QMessageBox.question(
                self, "Supprimer la catégorie", f"Supprimer la catégorie vide « {selected[0].label} » ?") == QMessageBox.Yes:
            self.app.attempt(self.app.library.delete_category, selected[0].id)
            self.app.library_changed.emit()

    # --- dossiers surveillés ------------------------------------------------
    def add_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Dossier à surveiller")
        if folder:
            self.app.watch_folders([Path(folder)])
            self.reload()

    def remove_folder(self) -> None:
        selected = self.folders.selected()
        if not selected:
            return
        answer = QMessageBox.question(self, "Ne plus surveiller", "Arrêter de surveiller ce ou ces dossiers et retirer leurs fiches "
                                      "de la bibliothèque ?\n\nLes fichiers restent sur le disque.")
        if answer != QMessageBox.Yes:
            return
        self.app.settings.watched_folders = [f for f in self.app.settings.watched_folders if f not in selected]
        self.app.settings.save()
        self.app.library.forget_folders([Path(f) for f in selected], [Path(f) for f in self.app.settings.watched_folders])
        self.app.library_changed.emit()

    # --- anomalies ----------------------------------------------------------
    def _reveal(self, tab: ListTab) -> None:
        for item in tab.selected()[:1]:
            self.app.reveal(item)

    def _remove(self, tab: ListTab) -> None:
        items = tab.selected()
        if items and confirm_removal(self, items):
            report = self.app.library.remove([i.id for i in items])
            for path, error in report.errors:
                self.app.message.emit(f"{path} : {error}", "error")
            self.app.library_changed.emit()

    def relink(self) -> None:
        selected = self.missing.selected()
        if len(selected) != 1:
            return
        path, _ = QFileDialog.getOpenFileName(self, f"Localiser {selected[0].file.name}", "", FILE_FILTER)
        if path and self.app.attempt(self.app.library.relink, selected[0].id, Path(path)):
            self.app.library_changed.emit()
            self.app.build_previews()

    def retry(self) -> None:
        items = self.failed.selected() or self.app.library.repo.select("c.preview_state = ?", (PREVIEW_FAILED,))
        self.app.build_previews([i.id for i in items], force=True)

    # --- sauvegardes --------------------------------------------------------
    def create_backup(self) -> None:
        self.app.jobs.run("Sauvegarde", lambda ctx: self.app.library.backup(tag="manuelle"),
                          lambda path: (self.app.message.emit(f"Base sauvegardée : {path.name}", "info"), self.reload()))

    def restore_backup(self) -> None:
        selected = self.backups.selected()
        if len(selected) != 1:
            return
        if self.app.jobs.active:
            QMessageBox.information(self, "Restaurer", "Attends la fin des tâches en cours, ou annule-les.")
            return
        answer = QMessageBox.question(self, "Restaurer", f"Remplacer la base actuelle par {selected[0].name} ?\n\n"
                                      "L'état actuel est d'abord sauvegardé. Aucun fichier CAO n'est modifié.")
        if answer == QMessageBox.Yes and self.app.attempt(self.app.library.restore, selected[0]):
            self.app.library_changed.emit()
            self.app.scan()
