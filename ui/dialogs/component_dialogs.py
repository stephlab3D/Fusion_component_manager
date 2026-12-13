"""Boîtes de dialogue liées aux composants et catégories."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QLineEdit,
                               QMessageBox, QPlainTextEdit, QRadioButton, QVBoxLayout)

from models.categories import ELECTRONIC, MECHANICAL, OTHER
from models.component import SUPPORTED_FORMATS, Component
from services.library import Library, Report
from ui.widgets.common import label

DOMAINS = [("Mécanique", MECHANICAL), ("Électronique", ELECTRONIC), ("Autre", OTHER)]
FILE_FILTER = f"Fichiers CAO ({' '.join('*' + e for e in sorted(SUPPORTED_FORMATS))})"


def dialog_buttons(dialog: QDialog, accept: str) -> QDialogButtonBox:
    box = QDialogButtonBox()
    confirm = box.addButton(accept, QDialogButtonBox.AcceptRole)
    confirm.setObjectName("primary")
    confirm.setDefault(True)
    box.addButton("Annuler", QDialogButtonBox.RejectRole)
    box.accepted.connect(dialog.accept)
    box.rejected.connect(dialog.reject)
    return box


def category_combo(library: Library, automatic: str = "") -> QComboBox:
    combo = QComboBox()
    combo.setMaxVisibleItems(26)
    if automatic:
        combo.addItem(automatic, None)
    for category in library.repo.categories():
        combo.addItem(category.label, category.id)
    return combo


class ImportDialog(QDialog):
    """Choix entre copie et indexation sur place."""
    def __init__(self, library: Library, paths: list[Path], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Importer des composants")
        self.setMinimumWidth(470)
        self.folders = [p for p in paths if p.is_dir()]
        column = QVBoxLayout(self)
        column.setSpacing(10)
        files = len(paths) - len(self.folders)
        parts = [f"{files} fichier(s)"] * bool(files) + [f"{len(self.folders)} dossier(s)"] * bool(self.folders)
        column.addWidget(label(" et ".join(parts), "section"))
        self.copy = QRadioButton("Copier dans la bibliothèque")
        self.link = QRadioButton("Indexer sur place et surveiller le dossier")
        group = QButtonGroup(self)
        group.addButton(self.copy)
        group.addButton(self.link)
        column.addWidget(self.copy)
        column.addWidget(label("Les originaux restent où ils sont, sans modification.", "muted"))
        only_folders = bool(self.folders) and not files
        self.link.setEnabled(only_folders)
        column.addWidget(self.link)
        column.addWidget(label("Aucune copie. Les nouveaux fichiers du dossier seront détectés à chaque scan."
                               if only_folders else "Disponible uniquement pour des dossiers.", "muted", wrap=True))
        self.copy.setChecked(True)
        form = QFormLayout()
        self.category = category_combo(library, "Classement automatique")
        self.link.toggled.connect(lambda on: self.category.setDisabled(on))
        form.addRow("Catégorie", self.category)
        column.addLayout(form)
        column.addWidget(dialog_buttons(self, "Importer"))


def show_report(parent, report: Report) -> None:
    """Résumé d'import ; doublons et erreurs sont détaillés."""
    box = QMessageBox(parent)
    box.setWindowTitle("Import interrompu" if report.cancelled else "Import terminé")
    box.setIcon(QMessageBox.Warning if report.errors else QMessageBox.Information)
    lines = [f"{len(report.added)} composant(s) ajouté(s)"]
    if report.duplicates:
        lines.append(f"{len(report.duplicates)} doublon(s) ignoré(s), déjà dans la bibliothèque")
    if report.errors:
        lines.append(f"{len(report.errors)} fichier(s) refusé(s)")
    box.setText("\n".join(lines))
    details = [f"Doublon : {path}\n    identique à « {name} »" for path, name in report.duplicates]
    details += [f"Refusé : {path}\n    {error}" for path, error in report.errors]
    if details:
        box.setDetailedText("\n".join(details))
    box.exec()


class EditDialog(QDialog):
    TEXT_FIELDS = [("reference", "Référence"), ("manufacturer", "Fabricant"), ("keywords", "Mots-clés"),
                   ("source", "Source"), ("url", "Page du fabricant"), ("license", "Licence")]

    def __init__(self, item: Component, parent=None):
        super().__init__(parent)
        self.item = item
        self.setWindowTitle("Modifier la fiche")
        self.setMinimumWidth(520)
        column = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit(item.name)
        form.addRow("Nom", self.name)
        form.addRow("", label("Le fichier d'origine garde son nom, seule la fiche change." if item.linked
                              else f"Le fichier sera renommé (extension {item.extension} conservée).", "muted"))
        self.fields = {}
        for key, title in self.TEXT_FIELDS:
            self.fields[key] = QLineEdit(getattr(item, key))
            form.addRow(title, self.fields[key])
        self.numbers = {}
        for key, title in (("diameter", "Diamètre"), ("length", "Longueur")):
            spin = QDoubleSpinBox(decimals=3, maximum=100000, suffix=" mm", specialValueText="Non renseigné")
            spin.setValue(getattr(item, key) or 0)
            self.numbers[key] = spin
            form.addRow(title, spin)
        self.description = QPlainTextEdit(item.description)
        self.description.setFixedHeight(80)
        form.addRow("Description", self.description)
        column.addLayout(form)
        column.addWidget(dialog_buttons(self, "Enregistrer"))

    def accept(self) -> None:
        url = self.fields["url"].text().strip()
        if url and not url.lower().startswith(("http://", "https://")):
            QMessageBox.warning(self, "Adresse invalide", "La page du fabricant doit commencer par http:// ou https://")
            return
        super().accept()

    def apply(self, library: Library) -> None:
        if self.name.text().strip() != self.item.name:
            library.rename(self.item.id, self.name.text())
        values = {key: field.text().strip() for key, field in self.fields.items()}
        values |= {key: spin.value() or None for key, spin in self.numbers.items()}
        values["description"] = self.description.toPlainText().strip()
        library.edit(self.item.id, **values)


class MoveDialog(QDialog):
    def __init__(self, library: Library, items: list[Component], parent=None):
        super().__init__(parent)
        self.library = library
        self.setWindowTitle("Changer de catégorie")
        self.setMinimumWidth(420)
        column = QVBoxLayout(self)
        column.addWidget(label(items[0].name if len(items) == 1 else f"{len(items)} composants", "section", wrap=True))
        form = QFormLayout()
        self.category = category_combo(library)
        self.category.setCurrentIndex(self.category.findData(items[0].category_id))
        self.subcategory = QComboBox(editable=True)
        self.category.currentIndexChanged.connect(self._fill)
        self._fill()
        if len(items) == 1:
            self.subcategory.setEditText(items[0].subcategory)
        form.addRow("Catégorie", self.category)
        form.addRow("Sous-catégorie", self.subcategory)
        column.addLayout(form)
        if any(i.linked for i in items):
            column.addWidget(label("Les fichiers indexés sur place ne bougent pas du disque, seule leur fiche change.",
                                   "muted", wrap=True))
        column.addWidget(dialog_buttons(self, "Déplacer"))

    def _fill(self) -> None:
        self.subcategory.clear()
        self.subcategory.addItem("")
        self.subcategory.addItems(self.library.repo.subcategories(self.category.currentData()))


class CategoryDialog(QDialog):
    def __init__(self, name: str = "", domain: str = MECHANICAL, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Catégorie")
        self.setMinimumWidth(380)
        column = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit(name)
        self.domain = QComboBox()
        for title, value in DOMAINS:
            self.domain.addItem(title, value)
        self.domain.setCurrentIndex(self.domain.findData(domain))
        form.addRow("Nom", self.name)
        form.addRow("Bibliothèque", self.domain)
        column.addLayout(form)
        column.addWidget(dialog_buttons(self, "Enregistrer"))


def confirm_removal(parent, items: list[Component]) -> bool:
    owned = [i for i in items if not i.linked]
    linked = len(items) - len(owned)
    lines = []
    if owned:
        lines.append(f"{len(owned)} fichier(s) de la bibliothèque seront placés dans la corbeille Windows.")
    if linked:
        lines.append(f"{linked} fiche(s) seront retirées de l'index. Les fichiers indexés sur place restent sur le disque.")
    box = QMessageBox(QMessageBox.Warning, "Supprimer", f"Supprimer « {items[0].name} » ?" if len(items) == 1
                      else f"Supprimer {len(items)} composants ?", parent=parent)
    box.setInformativeText("\n".join(lines))
    yes = box.addButton("Supprimer", QMessageBox.AcceptRole)
    cancel = box.addButton("Annuler", QMessageBox.RejectRole)
    box.setDefaultButton(cancel)
    box.exec()
    return box.clickedButton() is yes
