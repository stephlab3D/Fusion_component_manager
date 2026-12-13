"""Page du visualiseur 3D."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QButtonGroup, QFileDialog, QHBoxLayout, QPushButton, QStackedWidget, QVBoxLayout, QWidget

from models.component import Component
from ui.styles import theme
from ui.widgets.common import Page, button, human_count, label, tool
from ui.widgets.viewer import SOLID, SOLID_EDGES, WIREFRAME, MeshRequester, Viewer3D
from viewers.mesh_loader import VIEWABLE_FORMATS

VIEW_BUTTONS = [("Iso", "iso", "0"), ("Face", "face", "1"), ("Dessus", "dessus", "2"), ("Droite", "droite", "3"),
                ("Gauche", "gauche", "4"), ("Arrière", "arriere", "5"), ("Dessous", "dessous", "6")]


class ViewerPage(Page):
    def __init__(self, app):
        super().__init__(app, "Visualiseur 3D")
        self.item: Component | None = None
        self.path: Path | None = None
        self.ids: list[int] = []
        self.requester = MeshRequester(app)
        self.requester.setParent(self)
        self.requester.ready.connect(self._ready)
        self.requester.failed.connect(self._failed)
        self.requester.waiting.connect(self._waiting)

        self.previous = tool("previous", "Composant précédent (Page préc.)", lambda: self.step(-1))
        self.next = tool("next", "Composant suivant (Page suiv.)", lambda: self.step(1))
        self.previous.setShortcut(Qt.Key_PageUp)
        self.next.setShortcut(Qt.Key_PageDown)
        self.fusion = button("Ouvrir dans Fusion", "fusion", self._open_in_fusion)
        for widget in (self.previous, self.next, self.fusion, button("Ouvrir un fichier", "folder", self.choose)):
            self.header.addWidget(widget)

        self.name = label("Aucun composant affiché", "section")
        self.info = label("", "muted")
        titles = QHBoxLayout()
        titles.addWidget(self.name)
        titles.addWidget(self.info, 1)
        self.body.addLayout(titles)

        bar = QHBoxLayout()
        self.controls = QWidget()
        controls = QHBoxLayout(self.controls)
        controls.setContentsMargins(0, 0, 0, 0)
        modes = QButtonGroup(self)
        for icon, tip, mode in (("components", "Solide avec arêtes", SOLID_EDGES), ("solid", "Solide", SOLID),
                                ("wire", "Filaire", WIREFRAME)):
            choice = tool(icon, tip)
            choice.setCheckable(True)
            choice.setChecked(mode == SOLID_EDGES)
            choice.clicked.connect(lambda _=False, m=mode: self.viewer.set_mode(m))
            modes.addButton(choice)
            controls.addWidget(choice)
        controls.addSpacing(14)
        for text, name, key in VIEW_BUTTONS:
            choice = QPushButton(text)
            choice.setShortcut(key)
            choice.setToolTip(f"Vue {text.lower()} (touche {key})")
            choice.clicked.connect(lambda _=False, n=name: self.viewer.view(n))
            controls.addWidget(choice)
        controls.addSpacing(14)
        controls.addWidget(tool("fit", "Ajuster à l'écran (F)", lambda: self.viewer.fit()))
        controls.itemAt(controls.count() - 1).widget().setShortcut("F")
        dimensions = tool("ruler", "Afficher les dimensions", lambda on: self.viewer.set_dimensions_visible(on), checkable=True)
        dimensions.blockSignals(True)
        dimensions.setChecked(True)
        dimensions.blockSignals(False)
        controls.addWidget(dimensions)
        bar.addWidget(self.controls)
        bar.addStretch()
        bar.addWidget(label("Gauche : tourner   Milieu : déplacer   Molette : zoomer", "muted"))
        self.body.addLayout(bar)

        self.stack = QStackedWidget()
        self.placeholder = QWidget()
        column = QVBoxLayout(self.placeholder)
        column.addStretch()
        self.status = label("Choisis un composant dans la bibliothèque, ou ouvre un fichier STEP, IGES, STL ou 3MF.", "muted", wrap=True)
        self.status.setAlignment(Qt.AlignCenter)
        column.addWidget(self.status)
        self.stop = button("Annuler", "cancel", self._cancel)
        self.stop.hide()
        column.addWidget(self.stop, 0, Qt.AlignCenter)
        column.addStretch()
        self.viewer = Viewer3D()
        self.stack.addWidget(self.placeholder)
        self.stack.addWidget(self.viewer)
        self.body.addWidget(self.stack, 1)
        self._update_controls(False)

    def show_component(self, component_id: int, ids: list[int]) -> None:
        item = self.app.library.repo.get(component_id)
        if not item:
            return
        self.item, self.ids = item, ids
        details = [t for t in (item.reference, item.manufacturer, item.category_label) if t]
        self._open(item.file, item.name, "   ·   ".join(details), item.uid)

    def choose(self) -> None:
        patterns = " ".join(f"*{e}" for e in sorted(VIEWABLE_FORMATS))
        path, _ = QFileDialog.getOpenFileName(self, "Ouvrir un fichier", "", f"Modèles 3D ({patterns})")
        if path:
            self.item, self.ids = None, []
            self._open(Path(path), Path(path).name, "Fichier hors bibliothèque")

    def step(self, offset: int) -> None:
        """Composant affichable suivant ou précédent dans la liste d'origine."""
        if not self.item or self.item.id not in self.ids:
            return
        position = self.ids.index(self.item.id) + offset
        while 0 <= position < len(self.ids):
            item = self.app.library.repo.get(self.ids[position])
            if item and item.extension in VIEWABLE_FORMATS:
                self.show_component(item.id, self.ids)
                return
            position += offset

    def _open(self, path: Path, name: str, info: str, key: str = "") -> None:
        self.path = path
        self._base_info = info
        self.name.setText(name)
        self.info.setText(info)
        if path.suffix.lower() in VIEWABLE_FORMATS:
            self.requester.request(path, key)
        else:
            self._failed(path, "Ce format ne s'affiche que dans Fusion 360.")

    def _open_in_fusion(self) -> None:
        if self.item:
            self.app.open_in_fusion(self.item)

    def _update_controls(self, shown: bool) -> None:
        self.controls.setEnabled(shown)
        self.fusion.setEnabled(self.item is not None)
        position = self.ids.index(self.item.id) if self.item and self.item.id in self.ids else -1
        self.previous.setEnabled(position > 0)
        self.next.setEnabled(0 <= position < len(self.ids) - 1)

    def _placeholder(self, text: str, color: str, busy: bool) -> None:
        self.status.setText(text)
        self.status.setStyleSheet(f"color: {color};")
        self.stop.setVisible(busy)
        self.stack.setCurrentWidget(self.placeholder)
        self._update_controls(False)

    def _waiting(self, path: Path) -> None:
        self._placeholder(f"Lecture de {path.name}…", theme.MUTED, True)

    def _failed(self, path: Path, error: str) -> None:
        self._placeholder(f"Affichage impossible : {error}", theme.WARN, False)

    def _cancel(self) -> None:
        self.requester.cancel()
        self._placeholder("Lecture annulée.", theme.MUTED, False)

    def _ready(self, path: Path, mesh) -> None:
        self.stack.setCurrentWidget(self.viewer)
        self.viewer.show_mesh(mesh)
        x, y, z = mesh.size
        self.info.setText(f"{self._base_info}   ·   {x:.2f} × {y:.2f} × {z:.2f} mm   ·   {human_count(len(mesh.triangles))} triangles")
        self._update_controls(True)
