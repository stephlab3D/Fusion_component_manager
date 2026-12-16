"""Paramètres de l'application."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QCheckBox, QFileDialog, QFormLayout, QHBoxLayout, QLineEdit, QMessageBox, QSpinBox, QWidget

from config.paths import LOG_DIR
from config.version import UPDATE_SOURCE, VERSION
from integrations.fusion360 import installer
from integrations.fusion360.launcher import find_fusion, reveal
from ui.styles import theme
from ui.widgets.common import Page, button, label, panel


class SettingsPage(Page):
    def __init__(self, app):
        super().__init__(app, "Paramètres")
        settings = app.settings
        frame, box = panel()
        form = QFormLayout()
        form.setVerticalSpacing(12)
        form.setHorizontalSpacing(24)
        box.addLayout(form)
        self.body.addWidget(frame)

        self.library = QLineEdit(settings.library_root, readOnly=True)
        form.addRow("Bibliothèque", self._with_button(self.library, "Changer", self.change_library))
        self.fusion = QLineEdit(settings.fusion_path, placeholderText="Détection automatique")
        self.fusion.editingFinished.connect(self._fusion_changed)
        form.addRow("Fusion 360", self._with_button(self.fusion, "Parcourir", self.choose_fusion))
        self.fusion_state = label("", "muted", wrap=True)
        form.addRow("", self.fusion_state)
        self.addin_state = label("", "muted", wrap=True)
        self.addin_install = button("Installer", slot=self.install_addin)
        self.addin_remove = button("Désinstaller", slot=self.remove_addin)
        addin = QWidget()
        row = QHBoxLayout(addin)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.addin_state, 1)
        row.addWidget(self.addin_install)
        row.addWidget(self.addin_remove)
        form.addRow("Module dans Fusion", addin)

        self.update_state = label("", "muted", wrap=True)
        updates = QWidget()
        row = QHBoxLayout(updates)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.update_state, 1)
        row.addWidget(button("Rechercher", slot=lambda: app.updater.check()))
        row.addWidget(button("Depuis un ZIP", slot=app.updater.choose_archive))
        form.addRow("Mises à jour", updates)
        self.update_source = QLineEdit(settings.update_source, placeholderText=UPDATE_SOURCE or "Dossier, ou adresse https de version.json")
        self.update_source.editingFinished.connect(lambda: self._set("update_source", self.update_source.text().strip()))
        form.addRow("", self._with_button(self.update_source, "Parcourir", self.choose_update_source))
        self.updates = QCheckBox("Rechercher une mise à jour au démarrage", checked=settings.check_updates)
        self.updates.toggled.connect(lambda on: self._set("check_updates", on))
        form.addRow("", self.updates)
        app.updater.state.connect(self.update_state.setText)
        self.update_state.setText(f"Version {VERSION}")

        self.scan = QCheckBox("Scanner la bibliothèque et les dossiers surveillés au démarrage", checked=settings.scan_on_start)
        self.scan.toggled.connect(lambda on: self._set("scan_on_start", on))
        self.thumbnails = QCheckBox("Calculer les miniatures et dimensions automatiquement", checked=settings.auto_thumbnails)
        self.thumbnails.toggled.connect(lambda on: self._set("auto_thumbnails", on))
        form.addRow("Automatisation", self.scan)
        form.addRow("", self.thumbnails)
        for key, title, low, high, suffix in (
                ("workers", "Conversions en parallèle *", 1, 32, ""), ("conversion_timeout", "Délai maximal par fichier *", 10, 3600, " s"),
                ("cache_limit_mb", "Cache des modèles 3D", 100, 100000, " Mo"), ("backup_keep", "Sauvegardes automatiques gardées", 1, 200, "")):
            spin = QSpinBox(minimum=low, maximum=high, suffix=suffix)
            spin.setValue(getattr(settings, key))
            spin.setFixedWidth(130)
            spin.valueChanged.connect(lambda value, k=key: self._set(k, value))
            form.addRow(title, spin)
        form.addRow("", label("* Pris en compte au prochain démarrage.", "muted"))
        logs = button("Ouvrir le dossier", "folder", lambda: app.attempt(reveal, LOG_DIR / "fcm.log"))
        logs.setFixedWidth(170)
        form.addRow("Journaux techniques", logs)
        self.body.addStretch()

    @staticmethod
    def _with_button(field: QLineEdit, text: str, slot) -> QWidget:
        widget = QWidget()
        row = QHBoxLayout(widget)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(field, 1)
        row.addWidget(button(text, slot=slot))
        return widget

    def reload(self) -> None:
        found = find_fusion(self.app.settings.fusion_path)
        self.fusion_state.setText(f"Détecté : {found}" if found else "Fusion 360 n'a pas été trouvé sur ce PC.")
        self.fusion_state.setStyleSheet(f"color: {theme.MUTED if found else theme.WARN};")

        state = installer.status(self.app.library.paths.root)
        self.addin_state.setText({"absent": "Non installé. Il ajoute la bibliothèque dans le menu Insérer de Fusion.",
                                  "obsolete": "À mettre à jour : version ou bibliothèque différente.",
                                  "installed": "Installé. Dans Fusion : Insérer, puis Bibliothèque de composants."}[state])
        self.addin_install.setText({"absent": "Installer", "obsolete": "Mettre à jour", "installed": "Réinstaller"}[state])
        self.addin_remove.setVisible(state != "absent")

    def install_addin(self) -> None:
        if self.app.attempt(installer.install, self.app.library.paths.root):
            self.app.message.emit("Module installé, actif au prochain démarrage de Fusion", "info")
        self.reload()

    def remove_addin(self) -> None:
        if QMessageBox.question(self, "Désinstaller le module", "Retirer le module de Fusion 360 ?\n"
                                "La bibliothèque n'est pas modifiée.") == QMessageBox.Yes:
            if self.app.attempt(installer.uninstall):
                self.app.message.emit("Module retiré, effectif au prochain démarrage de Fusion", "info")
            self.reload()

    def _set(self, key: str, value) -> None:
        setattr(self.app.settings, key, value)
        self.app.settings.save()

    def choose_update_source(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Dossier où les mises à jour sont déposées")
        if folder:
            self.update_source.setText(str(Path(folder)))
            self._set("update_source", str(Path(folder)))

    def choose_fusion(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Fusion 360", "", "Fusion360.exe (Fusion360.exe)")
        if path:
            self.fusion.setText(path)
            self._fusion_changed()

    def _fusion_changed(self) -> None:
        self._set("fusion_path", self.fusion.text().strip())
        self.reload()

    def change_library(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Dossier de la bibliothèque", str(Path(self.library.text()).parent))
        if not folder:
            return
        answer = QMessageBox.question(self, "Changer de bibliothèque", f"Utiliser la bibliothèque située dans\n{folder} ?\n\n"
                                      "L'ancienne n'est ni déplacée ni supprimée. Le changement s'applique au prochain démarrage.")
        if answer == QMessageBox.Yes:
            self._set("library_root", str(Path(folder)))
            self.library.setText(str(Path(folder)))
