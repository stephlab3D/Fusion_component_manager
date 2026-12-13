"""Recherche en ligne : la bibliothèque d'abord, puis les catalogues libres, puis les sites à ouvrir."""
from __future__ import annotations

from collections import OrderedDict
from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication, QPixmap
from PySide6.QtWidgets import (QComboBox, QFormLayout, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QScrollArea, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from online.downloads import STATE_LABELS
from online.http import read
from online.service import suggested_folder
from online.sources import CATALOGS, SITES, OnlinePart, Site
from ui.styles import theme
from ui.widgets.common import Page, button, human_count, label, panel

_LOCAL_ROWS = 5


def _tree(columns: list[tuple[str, int]]) -> QTreeWidget:
    tree = QTreeWidget()
    tree.setHeaderLabels([c[0] for c in columns])
    tree.setRootIsDecorated(False)
    tree.setUniformRowHeights(True)
    tree.setAlternatingRowColors(True)
    for index, (_, width) in enumerate(columns):
        tree.setColumnWidth(index, width)
    tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
    tree.header().setStretchLastSection(False)
    return tree


class OnlineDetails(QWidget):
    """Fiche d'une pièce en ligne et boutons de téléchargement."""
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.part: OnlinePart | None = None
        self._images: OrderedDict[str, QPixmap | None] = OrderedDict()
        self.setFixedWidth(330)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        frame, self.column = panel()
        outer.addWidget(frame)
        self.picture = QLabel(alignment=Qt.AlignCenter)
        self.picture.setFixedHeight(190)
        self.name = label("", "section", wrap=True)
        self.notice = label("", "warn", wrap=True)
        self.buttons = QVBoxLayout()
        self.column.addWidget(self.picture)
        self.column.addWidget(self.name)
        self.column.addWidget(self.notice)
        self.column.addLayout(self.buttons)
        self.column.addWidget(button("Ouvrir la page d'origine", "link", lambda: app.open_url(self.part.page_url)))
        content = QWidget()
        self.form = QFormLayout(content)
        self.form.setContentsMargins(0, 6, 0, 0)
        self.form.setVerticalSpacing(7)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(content)
        self.column.addWidget(scroll, 1)
        self.hide()

    def show_part(self, part: OnlinePart | None, owned: bool = False) -> None:
        self.part = part
        self.setVisible(part is not None)
        if part is None:
            return
        self.name.setText(part.name)
        self.notice.setText("Déjà dans ta bibliothèque." if owned else "")
        self.notice.setVisible(owned)
        while entry := self.buttons.takeAt(0):
            entry.widget().hide()            # la suppression n'a lieu qu'au prochain tour de boucle
            entry.widget().deleteLater()
        for index, file_format in enumerate(part.formats):
            self.buttons.addWidget(button(f"Télécharger en {file_format}", "download",
                                          lambda f=file_format: self.download(f), "primary" if index == 0 else ""))
        while self.form.rowCount():
            self.form.removeRow(0)
        folder = self.app.library.repo.categories()
        proposed = next((c.label for c in folder if c.folder == suggested_folder(part)), "Autres composants")
        for title, value in (("Source", CATALOGS[part.source].label), ("Rubrique", part.category),
                             ("Classement", f"{proposed} (proposé)"), ("Licence", part.license),
                             ("Description", part.description), ("Mots-clés", part.keywords)):
            if value:
                field = label(value, wrap=True)
                field.setTextFormat(Qt.PlainText)
                self.form.addRow(label(title, "muted"), field)
        self._show_image(part.image_url)

    def _show_image(self, url: str) -> None:
        self.picture.setPixmap(theme.pixmap("components", "#35506a", 64))
        if not url:
            return
        if url in self._images:
            if self._images[url]:
                self.picture.setPixmap(self._images[url])
            return

        def work(_ctx):
            try:
                return read(url, 8 * 1024 * 1024)
            except Exception:
                return b""                   # l'image est facultative, la fiche reste utilisable

        def done(data: bytes) -> None:
            picture = QPixmap()
            loaded = bool(data) and picture.loadFromData(data)
            if loaded:
                picture = picture.scaled(600, 380, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                picture.setDevicePixelRatio(2)
            self._images[url] = picture if loaded else None
            if len(self._images) > 60:
                self._images.popitem(last=False)
            if loaded and self.part and self.part.image_url == url:
                self.picture.setPixmap(picture)
        self.app.jobs.run("Image", work, done, visible=False)

    def download(self, file_format: str) -> None:
        item, new = self.app.downloads.add(self.part, file_format, suggested_folder(self.part))
        self.app.message.emit(f"« {item.name} » : " + ("téléchargement lancé, à suivre dans Téléchargements" if new else
                              f"déjà dans la liste ({STATE_LABELS[item.state].lower()})"), "info")


class OnlinePage(Page):
    def __init__(self, app):
        super().__init__(app, "Sources en ligne")
        self._serial = 0
        self._loaded = self._refreshing = False
        self._owned: set[str] = set()
        self.status = label("", "muted")
        self.header.addWidget(self.status)
        self.header.addWidget(button("Actualiser les catalogues", "online", lambda: self.refresh(force=True)))

        self.field = QLineEdit(placeholderText="Roulement 608, vis M4x20, JST-XH, poulie GT2…", clearButtonEnabled=True)
        self.field.setObjectName("searchField")
        self.field.addAction(theme.icon("search", theme.MUTED), QLineEdit.LeadingPosition)
        self.timer = QTimer(self, singleShot=True, interval=220)
        self.timer.timeout.connect(self.search)
        self.field.textChanged.connect(lambda: self.timer.start())
        self.field.returnPressed.connect(self.search)
        self.body.addWidget(self.field)

        row = QHBoxLayout()
        self.local_title = label("Dans ta bibliothèque", "section")
        row.addWidget(self.local_title, 1)
        self.see_all = button("Tout afficher", slot=lambda: app.window.search_library(self.field.text()))
        row.addWidget(self.see_all)
        self.body.addLayout(row)
        self.local = _tree([("Composant", 400), ("Catégorie", 220), ("Format", 80), ("Dimensions", 220)])
        self.local.itemDoubleClicked.connect(lambda item: app.show_component.emit(item.data(0, Qt.UserRole), []))
        self.body.addWidget(self.local)

        row = QHBoxLayout()
        self.online_title = label("En ligne, téléchargement libre", "section")
        row.addWidget(self.online_title, 1)
        self.source = QComboBox()
        self.source.addItem("Toutes les sources", "")
        for key, catalog in CATALOGS.items():
            self.source.addItem(catalog.label, key)
        self.source.currentIndexChanged.connect(lambda: self.search())
        row.addWidget(self.source)
        self.body.addLayout(row)
        content = QHBoxLayout()
        content.setSpacing(14)
        self.results = _tree([("Pièce", 400), ("Source", 120), ("Rubrique", 170), ("Formats", 100), ("Bibliothèque", 110)])
        self.results.currentItemChanged.connect(lambda item, _: self._select(item))
        content.addWidget(self.results, 1)
        self.details = OnlineDetails(app)
        content.addWidget(self.details)
        self.body.addLayout(content, 1)

        self.body.addWidget(label("Chercher ce texte sur un autre site (s'ouvre dans ton navigateur)", "section"))
        sites = QGridLayout()
        sites.setSpacing(8)
        for index, site in enumerate(SITES):
            sites.addWidget(button(site.label, "link", lambda s=site: self.open_site(s), tip=site.note), index // 5, index % 5)
        self.body.addLayout(sites)

    # --- catalogues ---------------------------------------------------------
    def reload(self) -> None:
        self._owned = self.app.library.repo.urls()
        if self._loaded:
            self.search()
            return
        self._loaded = True
        self.search()
        self.status.setText("Lecture des catalogues…   ")
        self.app.jobs.run("Lecture des catalogues", lambda ctx: self.app.online.load(), lambda _: self._ready(), visible=False)

    def _ready(self) -> None:
        self._show_status()
        self.search()
        if self.app.online.stale:
            self.refresh()

    def refresh(self, force: bool = False) -> None:
        if self._refreshing:
            return
        self._refreshing = True
        job = self.app.jobs.run("Mise à jour des catalogues", lambda ctx: self.app.online.refresh(ctx, force), self._refreshed)
        job.ended.connect(lambda: self.app.jobs.post(setattr, self, "_refreshing", False), Qt.DirectConnection)

    def _refreshed(self, errors: dict[str, str]) -> None:
        if errors:
            self.app.message.emit("Catalogue indisponible. " + " ; ".join(f"{k} : {v}" for k, v in errors.items()), "warning")
        self._show_status()
        self.search()

    def _show_status(self) -> None:
        online = self.app.online
        if not online.parts:
            self.status.setText("Aucun catalogue chargé   ")
            return
        oldest = datetime.fromtimestamp(min(online.updated.values()))
        self.status.setText(f"{human_count(len(online.parts))} pièces, à jour au {oldest:%d/%m/%Y}   ")

    # --- recherche ----------------------------------------------------------
    def search(self) -> None:
        self.timer.stop()
        self._serial += 1
        serial, text, source = self._serial, self.field.text().strip(), self.source.currentData()

        def work(_ctx):
            local = self.app.library.index.search(text) if text else None
            items = self.app.library.repo.get_many(local.ids[:_LOCAL_ROWS]) if local else []
            return local, items, self.app.online.search(text, source)
        self.app.jobs.run("Recherche en ligne", work, lambda result: self._show(serial, text, *result), visible=False)

    def _show(self, serial: int, text: str, local, items, online) -> None:
        if serial != self._serial:
            return
        for widget in (self.local_title, self.local, self.see_all):
            widget.setVisible(bool(text))
        if local:
            close = " proche(s), aucune correspondance exacte" if local.approximate else ""
            self.local_title.setText(f"Dans ta bibliothèque : {human_count(len(local.ids))}{close}")
            self.see_all.setEnabled(bool(local.ids))
            self.local.clear()
            for item in items:
                row = QTreeWidgetItem(self.local, [item.name, item.category_label, item.format, item.dimensions])
                row.setData(0, Qt.UserRole, item.id)
            self.local.setVisible(bool(items))
            height = self.local.sizeHintForRow(0) if items else 0
            self.local.setFixedHeight(self.local.header().sizeHint().height() + height * len(items) + 6)
        parts, total, approximate = online
        shown = f", les {len(parts)} premières affichées" if total > len(parts) else ""
        close = " proche(s), aucune correspondance exacte" if approximate else ""
        self.online_title.setText(f"En ligne, téléchargement libre : {human_count(total)}{close}{shown}")
        self.results.setUpdatesEnabled(False)
        self.results.clear()
        rows = []
        for part in parts:
            row = QTreeWidgetItem([part.name, CATALOGS[part.source].label, part.category, ", ".join(part.formats),
                                   "Présent" if part.page_url in self._owned else ""])
            row.setData(0, Qt.UserRole, part)
            row.setToolTip(0, part.name)
            rows.append(row)
        self.results.addTopLevelItems(rows)
        self.results.setUpdatesEnabled(True)
        self._select(None)

    def _select(self, row: QTreeWidgetItem | None) -> None:
        part = row.data(0, Qt.UserRole) if row else None
        self.details.show_part(part, bool(part) and part.page_url in self._owned)

    def open_site(self, site: Site) -> None:
        text = self.field.text().strip()
        if text and not site.search:
            QGuiApplication.clipboard().setText(text)
            self.app.message.emit(f"« {text} » copié, à coller dans la recherche de {site.label}", "info")
        self.app.open_url(site.url(text))
