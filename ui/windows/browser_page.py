"""Page de recherche et de consultation, réutilisée par quatre entrées du menu."""
from __future__ import annotations

from collections import Counter

from PySide6.QtCore import QItemSelectionModel, Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDoubleSpinBox, QHBoxLayout, QLineEdit, QMenu, QStackedWidget,
                               QVBoxLayout, QWidget)

from models.component import STATUS_MISSING, STATUS_OK, Component
from services.search import Filters, SearchResult
from ui.dialogs.component_dialogs import EditDialog, MoveDialog, confirm_removal
from ui.styles import theme
from ui.widgets.common import Page, button, human_count, label, panel, tool
from ui.widgets.component_views import ComponentModel, make_cards, make_table
from ui.widgets.details import DetailsPanel, SelectionPanel
from viewers.mesh_loader import VIEWABLE_FORMATS


class FacetCombo(QComboBox):
    """Liste dont les choix et les compteurs suivent les résultats courants."""
    def __init__(self, everything: str, changed):
        super().__init__()
        self.everything = everything
        self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(19)
        self.setMaxVisibleItems(26)
        self.addItem(everything, None)
        self.currentIndexChanged.connect(lambda: changed())

    def update_facet(self, counts: Counter, labels: dict | None = None) -> None:
        current = self.currentData()
        entries = {k: n for k, n in counts.items() if k not in ("", None)}
        if current is not None:
            entries.setdefault(current, 0)

        def name(key) -> str:
            return labels.get(key, str(key)) if labels else str(key)

        self.blockSignals(True)
        self.clear()
        self.addItem(self.everything, None)
        for key in sorted(entries, key=lambda k: name(k).lower()):
            self.addItem(f"{name(key)}  ({human_count(entries[key])})", key)
        self.setCurrentIndex(max(0, self.findData(current)))
        self.view().setMinimumWidth(self.view().sizeHintForColumn(0) + 36)
        self.blockSignals(False)


class BrowserPage(Page):
    FACETS = {"category_id": "Toutes les catégories", "subcategory": "Toutes les sous-catégories",
              "manufacturer": "Tous les fabricants", "format": "Tous les formats"}

    def __init__(self, app, title: str, domain: str = "", advanced: bool = False):
        super().__init__(app, title)
        self.domain = domain
        self._serial = 0
        self._view = 0
        self.model = ComponentModel(app.library, self)
        self.timer = QTimer(self, singleShot=True, interval=170)
        self.timer.timeout.connect(self.search)
        self._build_header()
        self._build_filters()
        self.advanced = self._advanced_panel() if advanced else {}
        self._build_results()
        app.components_updated.connect(self._updated)
        self.set_view(0)

    # --- construction -------------------------------------------------------
    def _build_header(self) -> None:
        self.count = label("", "muted")
        self.grid_button = tool("grid", "Afficher en cartes", lambda: self.set_view(0))
        self.table_button = tool("table", "Afficher en tableau", lambda: self.set_view(1))
        for widget in (self.count, self.grid_button, self.table_button):
            self.header.addWidget(widget)
        self.grid_button.setCheckable(True)
        self.table_button.setCheckable(True)

    def _build_filters(self) -> None:
        self.field = QLineEdit(placeholderText="Nom, référence, dimension… par exemple 6204-2RS, M4x20, JST-XH, diamètre 10",
                               clearButtonEnabled=True)
        self.field.setObjectName("searchField")
        self.field.addAction(theme.icon("search", theme.MUTED), QLineEdit.LeadingPosition)
        self.field.textChanged.connect(lambda: self.timer.start())
        self.field.returnPressed.connect(self.search)
        self.body.addWidget(self.field)
        QShortcut(QKeySequence.Find, self, self.focus_search)

        self.facets = {key: FacetCombo(everything, self.search) for key, everything in self.FACETS.items()}
        row = QHBoxLayout()
        for combo in self.facets.values():
            row.addWidget(combo)
        row.addWidget(button("Réinitialiser", slot=self.reset))
        row.addStretch()
        self.body.addLayout(row)

    def _advanced_panel(self) -> dict:
        frame, row = panel(QHBoxLayout, 12)
        fields = {}

        def number(key: str) -> QDoubleSpinBox:
            spin = QDoubleSpinBox(maximum=100000, decimals=2, specialValueText="—", suffix=" mm")
            spin.setFixedWidth(104)
            spin.valueChanged.connect(lambda: self.timer.start())
            fields[key] = spin
            return spin

        for title, low, high in (("Diamètre", "diameter_min", "diameter_max"), ("Longueur", "length_min", "length_max")):
            row.addWidget(label(f"{title} de", "muted"))
            row.addWidget(number(low))
            row.addWidget(label("à", "muted"))
            row.addWidget(number(high))
            row.addSpacing(10)
        row.addWidget(label("Encombrement max.", "muted"))
        row.addWidget(number("max_size"))
        row.addSpacing(10)
        status = QComboBox()
        for text, value in (("Tous les états", ""), ("Fichier présent", STATUS_OK), ("Fichier manquant", STATUS_MISSING)):
            status.addItem(text, value)
        status.currentIndexChanged.connect(lambda: self.search())
        fields["status"] = status
        row.addWidget(status)
        row.addStretch()
        self.body.addWidget(frame)
        return fields

    def _build_results(self) -> None:
        self.notice = label("Aucune correspondance exacte : voici les références les plus proches.", "warn")
        self.notice.hide()
        self.body.addWidget(self.notice)
        content = QHBoxLayout()
        content.setSpacing(14)
        self.stack = QStackedWidget()
        self.cards = make_cards(self.app.library, self.model)
        self.table = make_table(self.model)
        self.table.setSelectionModel(self.cards.selectionModel())
        self.empty = self._empty_state()
        for view in (self.cards, self.table, self.empty):
            self.stack.addWidget(view)
        content.addWidget(self.stack, 1)
        self.details = DetailsPanel(self.app)
        self.many = SelectionPanel()
        content.addWidget(self.details)
        content.addWidget(self.many)
        self.body.addLayout(content, 1)

        self.details.edit.connect(self.edit)
        self.details.view.connect(self.view_3d)
        for source in (self.details, self.many):
            source.move.connect(self.move_selection)
            source.remove.connect(self.remove)
        self.cards.selectionModel().selectionChanged.connect(lambda *_: self._selection_changed())
        for view in (self.cards, self.table):
            view.doubleClicked.connect(lambda _: self.open_default())
            view.customContextMenuRequested.connect(lambda pos, v=view: self.menu(v, pos))
            for key, slot in ((QKeySequence.Delete, self.remove), ("F2", self.edit), ("Return", self.open_default)):
                QShortcut(QKeySequence(key), view, slot, context=Qt.WidgetShortcut)

    def _empty_state(self) -> QWidget:
        widget = QWidget()
        column = QVBoxLayout(widget)
        column.addStretch()
        self.empty_text = label("", "muted", wrap=True)
        self.empty_text.setAlignment(Qt.AlignCenter)
        column.addWidget(self.empty_text)
        self.empty_import = button("Importer des composants", "import", lambda: self.app.window.choose_import(), "primary")
        column.addWidget(self.empty_import, 0, Qt.AlignCenter)
        column.addStretch()
        return widget

    # --- recherche ----------------------------------------------------------
    def filters(self) -> Filters:
        chosen = {key: combo.currentData() for key, combo in self.facets.items()}
        result = Filters(domain=self.domain, category_id=chosen.get("category_id"), subcategory=chosen.get("subcategory") or "",
                         manufacturer=chosen["manufacturer"] or "", format=chosen["format"] or "")
        if self.advanced:
            value = {key: spin.value() or None for key, spin in self.advanced.items() if key != "status"}
            result.diameter = (value["diameter_min"], value["diameter_max"])
            result.length = (value["length_min"], value["length_max"])
            result.max_size = value["max_size"]
            result.status = self.advanced["status"].currentData()
        return result

    def reset(self) -> None:
        for widget in (self.field, *self.facets.values(), *self.advanced.values()):
            widget.blockSignals(True)
            if isinstance(widget, QComboBox):
                widget.setCurrentIndex(0)
            else:
                widget.clear() if isinstance(widget, QLineEdit) else widget.setValue(0)
            widget.blockSignals(False)
        self.search()

    def focus_search(self) -> None:
        self.field.setFocus()
        self.field.selectAll()

    def reload(self) -> None:
        self.search()

    def search(self) -> None:
        self.timer.stop()
        self._serial += 1
        serial, text, filters = self._serial, self.field.text(), self.filters()
        self.app.jobs.run("Recherche", self._query(text, filters), lambda result: self._show(serial, result), visible=False)

    def _query(self, text: str, filters: Filters):
        """Recherche à exécuter en tâche de fond."""
        return lambda ctx: self.app.library.index.search(text, filters)

    def _facet_labels(self) -> dict[str, dict]:
        return {"category_id": {c.id: c.label for c in self.app.library.repo.categories()}}

    def _show(self, serial: int, result: SearchResult) -> None:
        if serial != self._serial:
            return                           # une recherche plus récente est en cours
        if result.ids == self.model.ids:
            self.model.refresh(result.ids)
        else:
            selected = {i.id for i in self.selection()}
            self.model.set_ids(result.ids)
            header = self.table.horizontalHeader()
            header.blockSignals(True)
            header.setSortIndicator(-1, Qt.AscendingOrder)
            header.blockSignals(False)
            self._restore_selection(selected)
        labels = self._facet_labels()
        for key, combo in self.facets.items():
            combo.update_facet(result.facets[key], labels.get(key))
        self._show_count()
        self.notice.setVisible(result.approximate and bool(result.ids))
        if result.ids:
            self.stack.setCurrentIndex(self._view)
        else:
            empty_library = not len(self.app.library.index)
            self.empty_text.setText("La bibliothèque est vide. Glisse des fichiers ou un dossier dans la fenêtre."
                                    if empty_library else "Aucun composant ne correspond à cette recherche.")
            self.empty_import.setVisible(empty_library)
            self.stack.setCurrentWidget(self.empty)
        self._selection_changed()

    def _show_count(self) -> None:
        self.count.setText(f"{human_count(len(self.model.ids))} composant(s)   ")

    def _restore_selection(self, ids: set[int]) -> None:
        if not ids:
            return
        model, first = self.cards.selectionModel(), None
        for row, component_id in enumerate(self.model.ids):
            if component_id in ids:
                index = self.model.index(row, 0)
                model.select(index, QItemSelectionModel.Select | QItemSelectionModel.Rows)
                first = first or index
        if first:
            self._current_view().scrollTo(first)

    def _updated(self, ids: list[int]) -> None:
        self.model.refresh(ids)
        if self.details.item and self.details.item.id in ids:
            self._selection_changed()

    # --- sélection et actions -----------------------------------------------
    def set_view(self, index: int) -> None:
        self._view = index
        self.grid_button.setChecked(index == 0)
        self.table_button.setChecked(index == 1)
        self._show_count()
        if self.model.ids:
            self.stack.setCurrentIndex(index)

    def _current_view(self) -> QAbstractItemView:
        return self.table if self._view else self.cards

    def selection(self) -> list[Component]:
        rows = sorted(i.row() for i in self.cards.selectionModel().selectedRows())
        return self.app.library.repo.get_many([self.model.ids[r] for r in rows if r < len(self.model.ids)])

    def _selection_changed(self) -> None:
        count = len(self.cards.selectionModel().selectedRows())
        self.many.setVisible(count > 1)
        self.many.title.setText(f"{human_count(count)} composants sélectionnés")
        items = self.selection() if count == 1 else []
        self.details.show_item(items[0] if items else None)

    def view_3d(self) -> None:
        items = self.selection()
        if items:
            self.app.show_component.emit(items[0].id, self.model.ids)

    def open_default(self) -> None:
        items = self.selection()
        if len(items) == 1:
            if items[0].extension in VIEWABLE_FORMATS:
                self.view_3d()
            else:
                self.app.open_in_fusion(items[0])

    def edit(self) -> None:
        items = self.selection()
        if len(items) != 1:
            return
        dialog = EditDialog(items[0], self)
        if dialog.exec():
            self.app.attempt(dialog.apply, self.app.library)
            self.app.library_changed.emit()

    def move_selection(self) -> None:
        items = self.selection()
        if not items:
            return
        dialog = MoveDialog(self.app.library, items, self)
        if dialog.exec():
            ids = [i.id for i in items]
            category, subcategory = dialog.category.currentData(), dialog.subcategory.currentText().strip()
            self.app.jobs.run("Déplacement", lambda ctx: self.app.library.move(ids, category, subcategory),
                              lambda _: self.app.library_changed.emit())

    def remove(self) -> None:
        items = self.selection()
        if not items or not confirm_removal(self, items):
            return

        def done(report) -> None:
            self.app.library_changed.emit()
            for path, error in report.errors:
                self.app.message.emit(f"{path} : {error}", "error")
        self.app.jobs.run("Suppression", lambda ctx: self.app.library.remove([i.id for i in items]), done)

    def menu(self, view, position) -> None:
        items = self.selection()
        if not items:
            return
        menu = QMenu(self)

        def add(text, icon, slot, enabled=True) -> None:
            action = QAction(theme.icon(icon), text, menu)
            action.triggered.connect(lambda: slot())
            action.setEnabled(enabled)
            menu.addAction(action)

        if len(items) == 1:
            item = items[0]
            present = item.status == STATUS_OK
            add("Voir en 3D", "viewer", self.view_3d, present and item.extension in VIEWABLE_FORMATS)
            add("Ouvrir dans Fusion 360", "fusion", lambda: self.app.open_in_fusion(item), present)
            add("Ouvrir le dossier", "folder", lambda: self.app.reveal(item))
            add("Copier le chemin", "copy", lambda: self.app.copy_path(item))
            menu.addSeparator()
            add("Modifier ou renommer", "edit", self.edit)
        add("Changer de catégorie", "move", self.move_selection)
        add("Recalculer l'aperçu", "image", lambda: self.app.build_previews([i.id for i in items], force=True))
        menu.addSeparator()
        add("Supprimer", "delete", self.remove)
        menu.exec(view.viewport().mapToGlobal(position))
