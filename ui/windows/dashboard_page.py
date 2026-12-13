"""Tableau de bord."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QListView, QProgressBar, QVBoxLayout, QWidget

from ui.styles import theme
from ui.widgets.common import Page, button, human_count, human_size, label, panel
from ui.widgets.component_views import CardDelegate, ComponentModel, make_cards

TILES = [("total", "Composants", "components"), ("mecanique", "Mécaniques", "mechanical"),
         ("electronique", "Électroniques", "electronic"), ("step", "Fichiers STEP", "files"),
         ("f3d", "Fichiers F3D", "fusion"), ("size", "Espace occupé", "folder")]


class DashboardPage(Page):
    def __init__(self, app):
        super().__init__(app, "Tableau de bord")
        self.header.addWidget(button("Scanner", "scan", lambda: app.scan()))
        self.header.addWidget(button("Importer", "import", lambda: app.window.choose_import(), "primary"))
        tiles = QGridLayout()
        tiles.setSpacing(12)
        self.values = {}
        for column, (key, title, icon) in enumerate(TILES):
            frame, box = panel()
            top = QHBoxLayout()
            picture = label()
            picture.setPixmap(theme.pixmap(icon, theme.ACCENT, 20))
            top.addWidget(picture)
            top.addWidget(label(title, "muted"), 1)
            box.addLayout(top)
            self.values[key] = label("0", "statValue")
            box.addWidget(self.values[key])
            tiles.addWidget(frame, 0, column)
            tiles.setColumnStretch(column, 1)
        self.body.addLayout(tiles)

        panels = QWidget()
        panels.setMaximumHeight(250)         # évite de grands panneaux vides sur les écrans hauts
        middle = QHBoxLayout(panels)
        middle.setContentsMargins(0, 0, 0, 0)
        middle.setSpacing(12)
        frame, self.health = panel()
        self.health.addWidget(label("État de la bibliothèque", "section"))
        self.health_rows = QVBoxLayout()
        self.health_rows.setSpacing(8)
        self.health.addLayout(self.health_rows)
        self.health.addStretch()
        middle.addWidget(frame, 2)
        frame, box = panel()
        box.addWidget(label("Catégories les plus remplies", "section"))
        self.bars = QGridLayout()
        self.bars.setHorizontalSpacing(12)
        self.bars.setColumnStretch(1, 1)
        box.addLayout(self.bars)
        box.addStretch()
        middle.addWidget(frame, 3)
        self.body.addWidget(panels)

        self.body.addWidget(label("Derniers composants importés", "section"))
        self.model = ComponentModel(app.library, self)
        self.recent = make_cards(app.library, self.model)
        self.recent.setWrapping(False)
        self.recent.setFlow(QListView.LeftToRight)
        self.recent.setHorizontalScrollMode(QListView.ScrollPerPixel)
        self.recent.setFixedHeight(CardDelegate.SIZE.height() + 16)
        self.recent.setIconSize(QSize(120, 120))
        self.recent.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.recent.doubleClicked.connect(lambda index: app.show_component.emit(self.model.ids[index.row()], self.model.ids))
        self.body.addWidget(self.recent)
        self.body.addStretch()
        app.components_updated.connect(self.model.refresh)

    @staticmethod
    def _empty(layout) -> None:
        while layout.count():
            entry = layout.takeAt(0)
            if entry.widget():
                entry.widget().deleteLater()

    def _health_row(self, text: str, icon: str, color: str, target: str = "") -> None:
        row = QWidget()
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        picture = label()
        picture.setPixmap(theme.pixmap(icon, color, 16))
        line.addWidget(picture)
        line.addWidget(label(text), 1)
        if target:
            line.addWidget(button("Voir", slot=lambda: self.app.navigate.emit(target)))
        self.health_rows.addWidget(row)

    def reload(self) -> None:
        stats = self.app.library.repo.stats()
        for key, _, _ in TILES:
            self.values[key].setText(human_size(stats[key]) if key == "size" else human_count(stats[key]))
        self._empty(self.health_rows)
        for key, text, icon in (("missing", "fichier(s) introuvable(s)", "warning"),
                                ("duplicates", "doublon(s) exact(s)", "copy"),
                                ("failed", "aperçu(s) impossible(s)", "image")):
            if stats[key]:
                self._health_row(f"{human_count(stats[key])} {text}", icon, theme.WARN, f"files:{key}")
        if self.health_rows.count() == 0:
            self._health_row("Aucun problème détecté" if stats["total"] else "Bibliothèque vide", "components", theme.OK)
        if stats["pending"]:
            self._health_row(f"{human_count(stats['pending'])} aperçu(s) à calculer", "image", theme.MUTED)
        self._health_row(f"{human_count(stats['linked'])} fichier(s) indexé(s) sur place", "link", theme.MUTED)

        self._empty(self.bars)
        top = sorted((c for c in self.app.library.repo.categories() if c.count), key=lambda c: -c.count)[:6]
        for row, category in enumerate(top):
            bar = QProgressBar()
            bar.setTextVisible(False)
            bar.setRange(0, top[0].count)
            bar.setValue(category.count)
            self.bars.addWidget(label(category.label), row, 0)
            self.bars.addWidget(bar, row, 1)
            self.bars.addWidget(label(human_count(category.count), "muted"), row, 2, Qt.AlignRight)
        self.model.set_ids(self.app.library.repo.select_ids(order="c.imported_at DESC, c.id DESC LIMIT 20"))


