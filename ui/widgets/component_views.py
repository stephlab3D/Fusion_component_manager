"""Modèle paresseux et affichage en cartes ou en tableau."""
from __future__ import annotations

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap, QPixmapCache
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QListView, QStyle, QStyledItemDelegate, QTableView

from models.component import PREVIEW_FAILED, STATUS_MISSING, Component
from ui.styles import theme
from ui.widgets.common import human_size

COLUMNS = [
    ("Nom", lambda c: c.name, "c.name COLLATE NOCASE", 300),
    ("Référence", lambda c: c.reference, "c.reference COLLATE NOCASE", 130),
    ("Fabricant", lambda c: c.manufacturer, "c.manufacturer COLLATE NOCASE", 130),
    ("Catégorie", lambda c: c.category_label, "k.label COLLATE NOCASE", 190),
    ("Sous-catégorie", lambda c: c.subcategory, "c.subcategory COLLATE NOCASE", 150),
    ("Format", lambda c: c.format, "c.format", 70),
    ("Dimensions", lambda c: c.dimensions, "c.dim_x * c.dim_y * c.dim_z", 170),
    ("Taille", lambda c: human_size(c.size), "c.size", 80),
    ("Importé le", lambda c: c.imported_at.replace("T", " ")[:16], "c.imported_at", 130),
]
_BLOCK = 200


class ComponentModel(QAbstractTableModel):
    def __init__(self, library, parent=None):
        super().__init__(parent)
        self.library = library
        self.ids: list[int] = []
        self._cache: dict[int, Component] = {}

    def set_ids(self, ids: list[int]) -> None:
        self.beginResetModel()
        self.ids = ids
        self._cache.clear()
        self.endResetModel()

    def refresh(self, ids: list[int]) -> None:
        for component_id in ids:
            self._cache.pop(component_id, None)
        if self.ids:
            self.dataChanged.emit(self.index(0, 0), self.index(len(self.ids) - 1, len(COLUMNS) - 1))

    def component(self, row: int) -> Component | None:
        component_id = self.ids[row]
        if component_id not in self._cache:
            start = row - row % _BLOCK
            block = self.library.repo.get_many(self.ids[start:start + _BLOCK])
            if len(self._cache) > 20 * _BLOCK:
                self._cache.clear()
            self._cache.update((c.id, c) for c in block)
        return self._cache.get(component_id)

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.ids)

    def columnCount(self, parent=QModelIndex()) -> int:
        return len(COLUMNS)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or role not in (Qt.DisplayRole, Qt.ToolTipRole, Qt.UserRole, Qt.ForegroundRole):
            return None
        item = self.component(index.row())
        if item is None:
            return None
        if role == Qt.UserRole:
            return item
        if role == Qt.ForegroundRole:
            return QColor(theme.DANGER) if item.status == STATUS_MISSING and index.column() == 0 else None
        if role == Qt.ToolTipRole:
            return item.path
        return COLUMNS[index.column()][1](item)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return COLUMNS[section][0]
        return None

    def sort(self, column: int, order=Qt.AscendingOrder) -> None:
        if not self.ids:
            return
        wanted = set(self.ids)
        direction = "ASC" if order == Qt.AscendingOrder else "DESC"
        self.set_ids([i for i in self.library.repo.select_ids(order=f"{COLUMNS[column][2]} {direction}, c.id")
                      if i in wanted])


def thumbnail(library, item: Component, size: int) -> QPixmap | None:
    if not item.thumbnail:
        return None
    key = f"{item.uid}:{size}:{item.mtime}:{item.preview_state}"
    result = QPixmapCache.find(key)
    if result is None or result.isNull():
        source = QPixmap(str(library.paths.thumbnails / item.thumbnail))
        if source.isNull():
            return None
        result = source.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        QPixmapCache.insert(key, result)
    return result


class CardDelegate(QStyledItemDelegate):
    SIZE = QSize(192, 238)

    def __init__(self, library, parent=None):
        super().__init__(parent)
        self.library = library

    def sizeHint(self, option, index) -> QSize:
        return self.SIZE

    @staticmethod
    def _two_lines(text: str, metrics, width: int) -> list[str]:
        """Les références longues ne diffèrent souvent que par la fin : le nom est coupé, pas masqué."""
        if metrics.horizontalAdvance(text) <= width:
            return [text]
        fit = next(n for n in range(len(text), 0, -1) if metrics.horizontalAdvance(text[:n]) <= width)
        cut = max(text.rfind(c, fit // 2, fit) for c in " _-")
        fit = cut + 1 if cut > 0 else fit
        return [text[:fit], metrics.elidedText(text[fit:].lstrip(), Qt.ElideMiddle, width)]

    def paint(self, painter: QPainter, option, index) -> None:
        item: Component = index.data(Qt.UserRole)
        if item is None:
            return
        painter.save()
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        card = QRectF(option.rect).adjusted(5, 5, -5, -5)
        selected = bool(option.state & QStyle.State_Selected)
        hovered = bool(option.state & QStyle.State_MouseOver)
        path = QPainterPath()
        path.addRoundedRect(card, 8, 8)
        painter.fillPath(path, QColor(theme.RAISED if selected or hovered else theme.PANEL))
        painter.setPen(QPen(QColor(theme.ACCENT if selected else theme.BORDER), 1.6 if selected else 1))
        painter.drawPath(path)

        area = QRect(int(card.x()) + 8, int(card.y()) + 8, int(card.width()) - 16, 126)
        ratio = painter.device().devicePixelRatioF()
        picture = thumbnail(self.library, item, int(126 * ratio))
        if picture:
            width, height = picture.width() / ratio, picture.height() / ratio
            painter.drawPixmap(QRectF(area.center().x() - width / 2, area.center().y() - height / 2, width, height),
                               picture, QRectF(picture.rect()))
        else:
            failed = item.preview_state == PREVIEW_FAILED
            placeholder = theme.pixmap("warning" if failed else "components", theme.WARN if failed else "#35506a", 40)
            painter.drawPixmap(area.center().x() - 20, area.center().y() - 20, placeholder)

        left, width = int(card.x()) + 11, int(card.width()) - 22
        missing = item.status == STATUS_MISSING
        font = QFont(option.font)
        font.setWeight(QFont.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(theme.DANGER if missing else theme.TEXT))
        for line, text in enumerate(self._two_lines(item.name, painter.fontMetrics(), width)):
            painter.drawText(QRect(left, int(card.y()) + 137 + 17 * line, width, 18), Qt.AlignVCenter | Qt.AlignLeft, text)
        font.setWeight(QFont.Normal)
        font.setPixelSize(12)
        painter.setFont(font)
        painter.setPen(QColor(theme.MUTED))
        second = "Fichier introuvable" if missing else item.dimensions or item.category_label
        painter.drawText(QRect(left, int(card.y()) + 174, width, 18), Qt.AlignVCenter | Qt.AlignLeft,
                         painter.fontMetrics().elidedText(second, Qt.ElideRight, width))
        bottom = QRect(left, int(card.y()) + 197, width, 20)
        painter.drawText(bottom, Qt.AlignVCenter | Qt.AlignRight, human_size(item.size))
        painter.setPen(QColor(theme.ACCENT))
        painter.drawText(bottom, Qt.AlignVCenter | Qt.AlignLeft, item.format)
        if item.linked:
            painter.drawPixmap(left + painter.fontMetrics().horizontalAdvance(item.format) + 7, bottom.y() + 3,
                               theme.pixmap("link", theme.MUTED, 14))
        painter.restore()


def _common(view: QAbstractItemView, model: ComponentModel) -> None:
    view.setModel(model)
    view.setSelectionMode(QAbstractItemView.ExtendedSelection)
    view.setSelectionBehavior(QAbstractItemView.SelectRows)
    view.setEditTriggers(QAbstractItemView.NoEditTriggers)
    view.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
    view.setContextMenuPolicy(Qt.CustomContextMenu)
    view.verticalScrollBar().setSingleStep(28)


def make_cards(library, model: ComponentModel) -> QListView:
    view = QListView()
    view.setObjectName("cards")
    _common(view, model)
    view.setViewMode(QListView.IconMode)
    view.setResizeMode(QListView.Adjust)
    view.setMovement(QListView.Static)
    view.setUniformItemSizes(True)
    view.setLayoutMode(QListView.Batched)
    view.setBatchSize(500)
    view.setMouseTracking(True)
    view.setItemDelegate(CardDelegate(library, view))
    return view


def make_table(model: ComponentModel) -> QTableView:
    view = QTableView()
    _common(view, model)
    view.setAlternatingRowColors(True)
    view.setShowGrid(False)
    view.setWordWrap(False)
    view.verticalHeader().hide()
    view.verticalHeader().setDefaultSectionSize(32)
    view.horizontalHeader().setHighlightSections(False)
    view.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    view.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
    for column, (_, _, _, width) in enumerate(COLUMNS):
        view.setColumnWidth(column, width)
    view.horizontalHeader().setSortIndicatorShown(True)
    view.horizontalHeader().setSortIndicator(-1, Qt.AscendingOrder)
    view.horizontalHeader().setSectionsClickable(True)
    view.horizontalHeader().sortIndicatorChanged.connect(
        lambda column, order: model.sort(column, order) if column >= 0 else None)
    return view
