"""Panneau latéral : fiche du composant sélectionné et actions."""
from __future__ import annotations

from html import escape

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFormLayout, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from collection.domain import sub_label
from collection.domains import family_label
from collection.verify import STATE_LABELS
from models.component import PREVIEW_FAILED, STATUS_MISSING, Component
from ui.styles import theme
from ui.widgets.common import button, human_size, label, panel, tool
from ui.widgets.component_views import thumbnail
from viewers.mesh_loader import VIEWABLE_FORMATS

PANEL_WIDTH = 320


class DetailsPanel(QWidget):
    edit = Signal()
    move = Signal()
    remove = Signal()
    view = Signal()

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.item: Component | None = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        frame, column = panel()
        outer.addWidget(frame)
        self.picture = QLabel(alignment=Qt.AlignCenter)
        self.picture.setMinimumHeight(210)
        self.name = label("", "section", wrap=True)
        self.name.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.notice = label("", "warn", wrap=True)
        column.addWidget(self.picture)
        column.addWidget(self.name)
        column.addWidget(self.notice)

        self.view_button = button("Voir en 3D", "viewer", self.view.emit, "primary")
        self.fusion_button = button("Ouvrir dans Fusion", "fusion", lambda: app.open_in_fusion(self.item))
        column.addWidget(self.view_button)
        column.addWidget(self.fusion_button)
        tools = QHBoxLayout()
        for icon, tip, slot in (("folder", "Ouvrir le dossier", lambda: app.reveal(self.item)),
                                ("copy", "Copier le chemin", lambda: app.copy_path(self.item)),
                                ("edit", "Modifier la fiche", self.edit.emit), ("move", "Changer de catégorie", self.move.emit),
                                ("delete", "Supprimer", self.remove.emit)):
            tools.addWidget(tool(icon, tip, slot))
        tools.addStretch()
        column.addLayout(tools)

        content = QWidget()
        self.form = QFormLayout(content)
        self.form.setContentsMargins(0, 6, 0, 0)
        self.form.setLabelAlignment(Qt.AlignLeft)
        self.form.setVerticalSpacing(7)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(content)
        column.addWidget(scroll, 1)
        self.setFixedWidth(PANEL_WIDTH)
        self.show_item(None)

    def show_item(self, item: Component | None) -> None:
        self.item = item
        self.setVisible(item is not None)
        if item is None:
            return
        picture = thumbnail(self.app.library, item, 400)
        if picture:
            picture = picture.copy()
            picture.setDevicePixelRatio(2)
            self.picture.setPixmap(picture)
        else:
            self.picture.setPixmap(theme.pixmap("components", "#35506a", 64))
        self.name.setText(item.name.replace("_", "_​"))
        missing = item.status == STATUS_MISSING
        notice = ""
        if missing:
            notice = "Fichier introuvable à l'emplacement enregistré."
        elif item.preview_state == PREVIEW_FAILED:
            notice = f"Aperçu impossible : {item.preview_error}"
        elif item.format == "F3D":
            notice = "Le format F3D est propriétaire : la géométrie ne s'ouvre que dans Fusion 360."
        self.notice.setText(notice)
        self.notice.setVisible(bool(notice))
        self.view_button.setVisible(item.extension in VIEWABLE_FORMATS)
        self.view_button.setEnabled(not missing)
        self.fusion_button.setEnabled(not missing)
        self._fill_form(item)

    def _fill_form(self, item: Component) -> None:
        while self.form.rowCount():
            self.form.removeRow(0)
        rows = [("Référence", item.reference), ("Fabricant", item.manufacturer), ("Catégorie", item.category_label),
                ("Sous-catégorie", item.subcategory), ("Dimensions", item.dimensions),
                ("Diamètre", f"{item.diameter:g} mm" if item.diameter else ""),
                ("Longueur", f"{item.length:g} mm" if item.length else ""), ("Format", f"{item.format} ({item.extension})"),
                ("Taille", human_size(item.size)), ("Description", item.description), ("Mots-clés", item.keywords),
                ("Source", item.source), ("Licence", item.license), ("Importé le", item.imported_at.replace("T", " ")),
                ("Rangement", "Indexé sur place" if item.linked else "Dans la bibliothèque"), ("Fichier", item.path)]
        if entry := self.app.collections["mecanique"].store.entry(item.id):
            rows[6:6] = [("Collection", f"{family_label(entry.family)} / {sub_label(entry.subfamily)}".rstrip(" /")),
                         ("Cotes nominales", entry.size.replace("_", " ")), ("Matière", entry.material),
                         ("Contrôle", f"{STATE_LABELS[entry.verification]}. {entry.finding}".strip()), ("Remarque", entry.note)]
        for title, value in rows:
            if value:
                # Les espaces de largeur nulle autorisent la coupure des longs chemins.
                field = label(value.replace("\\", "\\​").replace("_", "_​"), wrap=True)
                field.setTextFormat(Qt.PlainText)
                self.form.addRow(label(title, "muted"), field)
        if item.url:
            link = label(f'<a style="color:{theme.ACCENT}" href="{escape(item.url, quote=True)}">Ouvrir la page</a>')
            link.linkActivated.connect(self.app.open_url)
            self.form.addRow(label("Lien", "muted"), link)


class SelectionPanel(QWidget):
    """Remplace la fiche quand plusieurs composants sont sélectionnés."""
    move = Signal()
    remove = Signal()

    def __init__(self):
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        frame, column = panel()
        outer.addWidget(frame)
        outer.addStretch()
        self.title = label("", "section")
        column.addWidget(self.title)
        row = QHBoxLayout()
        row.addWidget(button("Déplacer", "move", self.move.emit))
        row.addWidget(button("Supprimer", "delete", self.remove.emit, "danger"))
        column.addLayout(row)
        self.setFixedWidth(PANEL_WIDTH)
        self.hide()
