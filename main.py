"""Point d'entrée de Fusion Component Manager.

Aucun import lourd au niveau du module : les processus de conversion réimportent ce fichier.
"""
from __future__ import annotations

import multiprocessing
import os
import sys

# NumPy réserve sinon un tampon par cœur (environ 700 Mo par processus), inutile ici.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")


def _configure_logging() -> None:
    import logging
    from logging.handlers import RotatingFileHandler

    from config.paths import LOG_DIR
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(LOG_DIR / "fcm.log", maxBytes=2_000_000, backupCount=5, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s : %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler])

    def unexpected(kind, value, trace) -> None:
        """Une erreur non prévue est enregistrée et montrée, jamais masquée."""
        logging.getLogger("fcm").critical("Erreur inattendue", exc_info=(kind, value, trace))
        from PySide6.QtWidgets import QApplication, QMessageBox
        if QApplication.instance():
            QMessageBox.critical(None, "Erreur inattendue", f"{kind.__name__} : {value}\n\nDétail dans {LOG_DIR / 'fcm.log'}")

    sys.excepthook = unexpected


def create_window():
    """Construit l'application ; séparé de main() pour les tests."""
    from pathlib import Path

    from PySide6.QtGui import QIcon, QPixmapCache
    from PySide6.QtWidgets import QApplication

    from config.paths import RESOURCE_DIR
    from config.settings import Settings
    from services.library import Library
    from ui.app import App
    from ui.styles.theme import apply_theme
    from ui.windows.main_window import MainWindow

    application = QApplication.instance() or QApplication(sys.argv)
    application.setApplicationName("Fusion Component Manager")
    application.setWindowIcon(QIcon(str(RESOURCE_DIR / "assets" / "icons" / "app.svg")))
    apply_theme(application)
    QPixmapCache.setCacheLimit(200 * 1024)
    settings = Settings.load()
    library = Library(Path(settings.library_root))
    library.load_index()
    app = App(settings, library)
    return application, app, MainWindow(app)


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1].startswith("--"):
        # Installation et remplacement : le journal ne doit pas bloquer le dossier du programme.
        import tempfile
        from pathlib import Path

        from config import paths
        paths.LOG_DIR = Path(tempfile.gettempdir()) / "FusionComponentManager"
        _configure_logging()
        if sys.argv[1] == "--installer":
            from ui.setup import run
            return run()
        from services.updates import command_line
        if command_line(sys.argv[1:]):
            return 0
        return 2
    _configure_logging()
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("FusionComponentManager")
    application, app, window = create_window()
    window.show()
    app.jobs.post(app.start)
    return application.exec()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
