"""Emplacements de l'application. Tout reste à côté du programme ou dans la bibliothèque :
rien n'est écrit dans %APPDATA%."""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
APP_DIR = Path(sys.executable).resolve().parent if FROZEN else RESOURCE_DIR
CONFIG_FILE = Path(os.environ.get("FCM_CONFIG", APP_DIR / "config" / "settings.json"))
LOG_DIR = Path(os.environ.get("FCM_LOGS", APP_DIR / "logs"))
LIBRARY_NAME = "FUSION_COMPONENT_LIBRARY"


@dataclass(frozen=True)
class LibraryPaths:
    """Arborescence d'une bibliothèque ; les données internes vivent dans `.fcm`."""
    root: Path

    @property
    def data(self) -> Path: return self.root / ".fcm"
    @property
    def database(self) -> Path: return self.data / "library.db"
    @property
    def thumbnails(self) -> Path: return self.data / "thumbnails"
    @property
    def cache(self) -> Path: return self.data / "cache"
    @property
    def backups(self) -> Path: return self.data / "backups"
    @property
    def downloads(self) -> Path: return self.data / "downloads"
    @property
    def catalogs(self) -> Path: return self.data / "catalogs"
    @property
    def scan_request(self) -> Path: return self.data / "scan.request"

    def create(self) -> None:
        for folder in (self.root, self.data, self.thumbnails, self.cache, self.backups, self.downloads):
            folder.mkdir(parents=True, exist_ok=True)
