"""Liste à colonnes avec explication et boutons, utilisée par les pages de gestion."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractItemView, QHBoxLayout, QHeaderView, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from ui.widgets.common import button, label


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
