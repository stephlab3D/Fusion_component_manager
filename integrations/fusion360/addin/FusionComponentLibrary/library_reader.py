"""Lecture seule de la bibliothèque, sans dépendance à Fusion (testable séparément).

`core/` contient le moteur de recherche de l'application, copié par l'installateur.
"""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

from .core.component import Component
from .core.search import Filters, SearchIndex

INSERTABLE = ("STEP", "F3D", "IGES", "STL", "3MF")


class LibraryReader:
    def __init__(self, config_file: Path):
        self.root = Path(json.loads(config_file.read_text("utf-8"))["library_root"])
        self.database = self.root / ".fcm" / "library.db"
        if not self.database.is_file():
            raise FileNotFoundError(f"Bibliothèque introuvable : {self.root}")
        self._con = sqlite3.connect(f"{self.database.as_uri()}?mode=ro", uri=True, check_same_thread=False)
        self._con.row_factory = sqlite3.Row
        self._version = None
        self._items: dict[int, Component] = {}
        self._index = SearchIndex()

    def close(self) -> None:
        self._con.close()

    def _sync(self) -> None:
        """Recharge l'index si l'application a modifié la base depuis la dernière lecture."""
        version = self._con.execute("PRAGMA data_version").fetchone()[0]
        if version == self._version:
            return
        rows = self._con.execute("SELECT c.*, k.label AS category_label, k.domain AS domain FROM components c "
                                 "JOIN categories k ON k.id = c.category_id WHERE c.status = 'ok'")
        self._items = {r["id"]: Component(**dict(r)) for r in rows}
        self._index.rebuild(self._items.values())
        self._version = version

    def categories(self) -> list[dict]:
        return [dict(r) for r in self._con.execute("SELECT id, label, folder FROM categories ORDER BY folder")]

    def search(self, text: str, category_id: int | None = None, offset: int = 0, limit: int = 60) -> dict:
        self._sync()
        result = self._index.search(text, Filters(category_id=category_id))
        thumbnails = self.root / ".fcm" / "thumbnails"
        page = [self._items[i] for i in result.ids[offset:offset + limit]]
        return {"total": len(result.ids), "approximate": result.approximate, "offset": offset, "items": [
            {"id": c.id, "name": c.name, "format": c.format, "dimensions": c.dimensions or c.category_label, "path": c.path,
             "thumbnail": (thumbnails / c.thumbnail).as_uri() if c.thumbnail else ""} for c in page]}

    def get(self, component_id: int) -> Component:
        self._sync()
        item = self._items.get(component_id)
        if item is None:
            raise LookupError("Ce composant n'est plus dans la bibliothèque")
        if not item.file.is_file():
            raise FileNotFoundError(f"Fichier introuvable : {item.path}")
        return item

    def export_targets(self, name: str, category_id: int, extension: str) -> tuple[Path, Path]:
        """(fichier de travail, destination libre). Le fichier n'arrive dans la catégorie qu'une fois complet."""
        folder = next((c["folder"] for c in self.categories() if c["id"] == category_id), None)
        if folder is None:
            raise LookupError("Catégorie introuvable")
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")[:180]
        if not name:
            raise ValueError("Donne un nom au composant")
        (self.root / folder).mkdir(exist_ok=True)
        working = self.root / ".fcm" / "exports"
        working.mkdir(exist_ok=True)
        target, number = self.root / folder / f"{name}{extension}", 2
        while target.exists():
            target = self.root / folder / f"{name} ({number}){extension}"
            number += 1
        return working / target.name, target

    def request_scan(self) -> None:
        """L'application, si elle est ouverte, indexe le nouveau fichier ; sinon ce sera à son démarrage."""
        (self.root / ".fcm" / "scan.request").touch()
