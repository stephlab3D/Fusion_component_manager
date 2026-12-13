"""Collection mécanique ou électronique : la page de consultation habituelle, limitée à la collection, avec ses actions propres."""
from __future__ import annotations

from collections import Counter
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QMessageBox, QVBoxLayout

from collection import reports
from collection.domain import Domain, sub_label
from collection.domains import family_label
from collection.verify import MANUAL, STATE_LABELS, UNCHECKED, VERIFIED
from services.search import Filters, SearchResult
from services.text import fold
from ui.dialogs.component_dialogs import FILE_FILTER, dialog_buttons, show_report
from ui.widgets.common import button, human_count, label, tool
from ui.widgets.list_tab import ListTab
from ui.windows.browser_page import BrowserPage

_OWN = ("family", "subfamily", "verification")
_MISSING = 3                                 # page des références indisponibles dans la pile de vues


class FamilyDialog(QDialog):
    """Choix d'une famille et d'une sous-famille de la collection."""
    def __init__(self, domain: Domain, title: str, text: str, accept: str, family: str = "", subfamily: str = "", parent=None):
        super().__init__(parent)
        self._domain = domain
        self.setWindowTitle(title)
        self.setMinimumWidth(440)
        column = QVBoxLayout(self)
        column.addWidget(label(text, wrap=True))
        form = QFormLayout()
        self.family, self.subfamily = QComboBox(), QComboBox()
        for key in domain.families:
            self.family.addItem(family_label(key), key)
        self.family.currentIndexChanged.connect(self._fill)
        self.family.setCurrentIndex(max(0, self.family.findData(family)))
        self._fill()
        self.subfamily.setCurrentIndex(max(0, self.subfamily.findData(subfamily)))
        form.addRow("Famille", self.family)
        form.addRow("Sous-famille", self.subfamily)
        column.addLayout(form)
        column.addWidget(dialog_buttons(self, accept))

    def _fill(self) -> None:
        self.subfamily.clear()
        for folder in self._domain.subfolders(self.family.currentData()):
            self.subfamily.addItem(sub_label(folder), folder)

    @property
    def choice(self) -> tuple[str, str]:
        return self.family.currentData(), self.subfamily.currentData()


class CollectionPage(BrowserPage):
    FACETS = {"family": "Toutes les familles", "subfamily": "Toutes les sous-familles", "manufacturer": "Tous les fabricants",
              "format": "Tous les formats", "verification": "Tous les contrôles"}

    def __init__(self, app, key: str):
        self._job = None
        self.collection = app.collections[key]
        self.scope = self.collection.domain
        super().__init__(app, self.scope.label)
        self.empty_text.setMaximumWidth(620)

    # --- construction -------------------------------------------------------
    def _build_header(self) -> None:
        super()._build_header()
        self.missing_button = tool("warning", "Références indisponibles et liens des fabricants", lambda: self.set_view(_MISSING))
        self.missing_button.setCheckable(True)
        self.header.addWidget(self.missing_button)
        self.actions = QHBoxLayout()
        self.summary = label("", "muted", wrap=True)
        self.actions.addWidget(self.summary, 1)
        for text, icon, slot, tip in (
                ("Ajouter des fichiers", "add", self.add_files, "Copier tes fichiers CAO dans une sous-famille"),
                ("Contrôler", "scan", self.verify, "Relire les fichiers et comparer leurs cotes à la référence"),
                ("Rapports", "files", self.write_reports, "Mettre à jour l'index CSV, le catalogue et les rapports, puis ouvrir le bilan"),
                ("Compléter la collection", "download", self.collect, "Chercher et télécharger les pièces libres manquantes")):
            self.actions.addWidget(button(text, icon, slot, "primary" if slot == self.collect else "", tip))
        self.body.addLayout(self.actions)

    def _build_results(self) -> None:
        super()._build_results()
        self.missing = ListTab([("Référence", 250), ("Famille", 200), ("Sous-famille", 190), ("Dimensions", 100), ("Site", 190),
                                ("Raison", 620)], "Aucun fichier utilisable en libre téléchargement. Ouvre la fiche, télécharge le STEP avec "
                               "ton compte, puis range-le avec « Ajouter des fichiers ».")
        self.missing.add_button("Ouvrir la fiche", "link", self.open_missing)
        self.missing.tree.doubleClicked.connect(lambda _: self.open_missing())
        self.stack.addWidget(self.missing)
        self.empty_import.hide()

    # --- recherche ----------------------------------------------------------
    def _query(self, text: str, filters: Filters):
        chosen = {key: self.facets[key].currentData() for key in _OWN}

        def run(ctx) -> SearchResult:
            entries = self.collection.store.entries()

            def accepted(entry, skip: str = "") -> bool:
                return all(key == skip or value is None or getattr(entry, key) == value for key, value in chosen.items())

            index = self.app.library.index
            result = index.search(text, replace(filters, within=frozenset(i for i, e in entries.items() if accepted(e))))
            found = [entries[i] for i in index.search(text, replace(filters, within=frozenset(entries))).ids]
            result.facets |= {key: Counter(getattr(e, key) for e in found if accepted(e, key)) for key in _OWN}
            return result
        return run

    def _facet_labels(self) -> dict[str, dict]:
        return {"family": {f: family_label(f) for f in self.scope.families}, "verification": STATE_LABELS,
                "subfamily": {s: sub_label(s) for f in self.scope.families for s in self.scope.subfolders(f)}}

    def reload(self) -> None:
        """Inscrit d'abord les fichiers déposés à la main dans les dossiers de la collection."""
        self.app.jobs.run("Collection", lambda ctx: self.collection.adopt(), lambda _: self.search(), visible=False)

    def _show(self, serial: int, result: SearchResult) -> None:
        super()._show(serial, result)
        if serial != self._serial:
            return
        rows = self.collection.store.summary()
        total = {key: sum(r[key] for r in rows) for key in ("total", "step", "f3d", "stl", VERIFIED, UNCHECKED, MANUAL)}
        self.summary.setText(
            f"{human_count(total['total'])} fichiers : {human_count(total['step'])} STEP, {total['f3d']} F3D, {total['stl']} STL.  "
            f"{human_count(total[VERIFIED])} vérifiés, {human_count(total[UNCHECKED])} non contrôlés, "
            f"{human_count(total[MANUAL])} à vérifier à la main." if rows else "")
        if not rows:
            self.empty_text.setText("La collection est vide. « Compléter la collection » télécharge les pièces librement accessibles, "
                                    f"{self.scope.volume}, et contrôle leurs cotes.")
        self.empty_import.hide()
        self._fill_missing()
        if self._view == _MISSING:
            self.set_view(_MISSING)

    def _fill_missing(self) -> None:
        tree, words = self.missing.tree, fold(self.field.text()).split()
        family, subfamily = (self.facets[key].currentData() for key in ("family", "subfamily"))
        tree.clear()
        for m in self.collection.store.missing():
            hay = fold(f"{m.reference} {family_label(m.family)} {sub_label(m.subfamily)} {m.size} {m.source}")
            if family in (None, m.family) and subfamily in (None, m.subfamily) and all(w in hay for w in words):
                self.missing.add([m.reference, family_label(m.family), sub_label(m.subfamily), m.size, m.source, m.note], m.url)

    def set_view(self, index: int) -> None:
        super().set_view(index)
        listing = index == _MISSING
        self.missing_button.setChecked(listing)
        if listing:
            self.count.setText(f"{human_count(self.missing.tree.topLevelItemCount())} lien(s)   ")
            self.stack.setCurrentIndex(_MISSING)
            self.cards.clearSelection()
        elif not self.model.ids:
            self.stack.setCurrentWidget(self.empty)

    def open_missing(self) -> None:
        for url in self.missing.selected()[:1]:
            self.app.open_url(url)

    # --- actions ------------------------------------------------------------
    def _start(self, title: str, work, done) -> None:
        """Une seule opération de collection à la fois."""
        if self._job in self.app.jobs.active:
            self.app.message.emit("Une opération est déjà en cours sur la collection", "info")
            return

        def finished(result) -> None:
            self.app.library_changed.emit()
            done(result)
        self._job = self.app.jobs.run(title, work, finished)

    def _changed(self, ids: list[int]) -> None:
        self.app.jobs.post(self.app.components_updated.emit, ids)

    def collect(self) -> None:
        answer = QMessageBox.question(
            self, "Compléter la collection",
            f"Interroger les sources libres ({', '.join(self.collection.sources)}) et télécharger les pièces absentes ?\n\n"
            f"La première collecte représente {self.scope.volume}. Elle peut être interrompue et reprendre plus tard. "
            "Aucun fichier existant n'est remplacé.")
        if answer != QMessageBox.Yes:
            return
        collection = self.collection

        def work(ctx):
            result = collection.run(ctx, refresh=True, on_batch=self._changed)
            reports.write(collection)
            return result

        def done(result) -> None:
            failures = [f"{name} : {error}" for report in result for name, error in report.errors]
            added = sum(r.downloaded for r in result)
            self.app.message.emit(f"Collection : {human_count(added)} fichier(s) ajouté(s), {len(failures)} échec(s)",
                                  "warning" if failures else "info")
            if failures:
                QMessageBox.warning(self, "Pièces non récupérées", "\n".join(failures[:15]) + (
                    f"\n… et {len(failures) - 15} autres" if len(failures) > 15 else ""))
        self._start(self.scope.label, work, done)

    def verify(self) -> None:
        """Contrôle la sélection, ou toutes les pièces affichées."""
        ids = [i.id for i in self.selection()] or list(self.model.ids)
        if not ids:
            return

        def done(states: Counter) -> None:
            self.app.message.emit(f"Contrôle terminé : {human_count(states[VERIFIED])} vérifiés, {human_count(states[UNCHECKED])} sans cote "
                                  f"à comparer, {human_count(states[MANUAL])} à vérifier à la main", "info")
        self._start("Contrôle de la collection", lambda ctx: self.collection.verify(ctx, ids, self._changed), done)

    def write_reports(self) -> None:
        def work(ctx) -> Path:
            self.collection.update_missing()
            return reports.write(self.collection)[-1]
        self._start("Rapports de la collection", work, lambda path: QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))))

    def add_files(self) -> None:
        names, _ = QFileDialog.getOpenFileNames(self, "Ajouter des fichiers à la collection", "", FILE_FILTER)
        if not names:
            return
        dialog = FamilyDialog(self.scope, "Ajouter à la collection", f"{len(names)} fichier(s) à copier. Les originaux ne sont pas touchés.", "Ajouter",
                              self.facets["family"].currentData() or "", self.facets["subfamily"].currentData() or "", self)
        if not dialog.exec():
            return
        family, subfamily = dialog.choice

        def work(ctx):
            report = self.collection.add_files([Path(n) for n in names], family, subfamily, ctx)
            self.collection.verify(ctx, report.added, self._changed)
            self.collection.update_missing()
            return report
        self._start("Ajout à la collection", work, lambda report: show_report(self, report))

    def move_selection(self) -> None:
        items = self.selection()
        entry = self.collection.store.entry(items[0].id) if items else None
        if not entry:
            return
        text = items[0].name if len(items) == 1 else f"{len(items)} composants"
        if any(i.linked for i in items):
            text += "\nLes fichiers indexés sur place ne bougent pas du disque, seule leur fiche change."
        dialog = FamilyDialog(self.scope, "Changer de famille", text, "Déplacer", entry.family, entry.subfamily, self)
        if dialog.exec():
            ids, choice = [i.id for i in items], dialog.choice
            self._start("Déplacement", lambda ctx: self.collection.reclassify(ids, *choice), lambda _: None)
