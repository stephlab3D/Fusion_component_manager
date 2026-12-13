"""Catalogues en mémoire : mise à jour, cache local et recherche avec le moteur de la bibliothèque."""
from __future__ import annotations

import json
import logging
import time
from dataclasses import asdict, replace
from pathlib import Path

from models.component import Component
from online.http import OnlineError
from online.sources import CATALOGS, Catalog, OnlinePart
from services.classifier import FALLBACK_FOLDER, classify
from services.context import JobContext
from services.search import SearchIndex

log = logging.getLogger(__name__)
MAX_AGE = 7 * 86400

# Rubriques de step.parts assez précises pour classer quand le nom ne suffit pas.
_FOLDERS = {"fastener": "06_VIS_ET_ECROUS", "spacer": "06_VIS_ET_ECROUS", "bearing": "01_ROULEMENTS",
            "pin": "03_ARBRES_ET_AXES", "profile": "12_PROFILES_ALUMINIUM", "enclosure": "18_BOITIERS_ET_CONNECTEURS"}


def suggested_folder(part: OnlinePart) -> str:
    """Catégorie proposée : d'après le nom, puis la rubrique de la source, puis ses mots-clés."""
    by_name = classify(part.name.replace(".", " ")).folder
    if by_name != FALLBACK_FOLDER:
        return by_name
    if part.category in _FOLDERS:
        return _FOLDERS[part.category]
    folder = classify(f"{part.keywords} {part.category}".replace(".", " ")).folder
    if folder == FALLBACK_FOLDER and part.category == "electronics":
        return "17_COMPOSANTS_ELECTRONIQUES"
    return folder


class OnlineService:
    def __init__(self, folder: Path, catalogs: dict[str, Catalog] | None = None):
        self.folder = folder
        self.catalogs = catalogs or CATALOGS
        self.parts: list[OnlinePart] = []
        self.index = SearchIndex()
        self.updated: dict[str, float] = {}
        self._etags: dict[str, str] = {}

    def _file(self, key: str) -> Path:
        return self.folder / f"{key}.json"

    def load(self) -> None:
        """Lit les catalogues gardés sur le disque."""
        by_source = {}
        for key in self.catalogs:
            try:
                data = json.loads(self._file(key).read_text("utf-8"))
                by_source[key] = [OnlinePart(**{**p, "formats": tuple(p["formats"])}) for p in data["parts"]]
                self.updated[key], self._etags[key] = data["updated"], data["etag"]
            except FileNotFoundError:
                continue
            except (OSError, ValueError, TypeError, KeyError):
                log.warning("Catalogue local illisible, il sera rechargé : %s", key, exc_info=True)
        self._publish(by_source)

    def _publish(self, by_source: dict[str, list[OnlinePart]]) -> None:
        parts = [part for key in self.catalogs for part in by_source.get(key, ())]
        index = SearchIndex()
        index.rebuild(Component(name=p.name, path="", format=" ".join(p.formats), category_id=0, id=i,
                                manufacturer=p.source, keywords=p.keywords, category_label=p.category,
                                description=p.description) for i, p in enumerate(parts))
        self.parts, self.index = parts, index

    @property
    def stale(self) -> bool:
        return any(time.time() - self.updated.get(key, 0) > MAX_AGE for key in self.catalogs)

    def refresh(self, ctx: JobContext | None = None, force: bool = False) -> dict[str, str]:
        """Met à jour les catalogues périmés. Renvoie les erreurs par source ; l'ancien contenu est conservé."""
        ctx = ctx or JobContext()
        errors, by_source = {}, {}
        for part in self.parts:
            by_source.setdefault(part.source, []).append(part)
        self.folder.mkdir(parents=True, exist_ok=True)
        for done, (key, catalog) in enumerate(self.catalogs.items()):
            ctx.check()
            ctx.progress(done, len(self.catalogs), catalog.label)
            if not force and time.time() - self.updated.get(key, 0) < MAX_AGE:
                continue
            try:
                result = catalog.fetch(self._etags.get(key, "") if key in by_source else "")
                if result:
                    parts, etag = result
                    if not parts:
                        raise OnlineError("catalogue vide ou présentation du site modifiée")
                    by_source[key], self._etags[key] = parts, etag
                self.updated[key] = time.time()
                self._save(key, by_source[key])
            except (OnlineError, OSError, ValueError, KeyError, TypeError) as exc:
                log.warning("Catalogue %s indisponible", key, exc_info=True)
                errors[catalog.label] = str(exc)
        self._publish(by_source)
        return errors

    def _save(self, key: str, parts: list[OnlinePart]) -> None:
        temporary = self._file(key).with_suffix(".tmp")
        temporary.write_text(json.dumps({"updated": self.updated[key], "etag": self._etags.get(key, ""),
                                         "parts": [asdict(p) for p in parts]}, ensure_ascii=False), "utf-8")
        temporary.replace(self._file(key))

    def search(self, text: str, source: str = "", limit: int = 300) -> tuple[list[OnlinePart], int, bool]:
        """(résultats affichés, nombre total, correspondance approximative)"""
        parts, index = self.parts, self.index
        result = index.search(text)
        found = [parts[i] for i in result.ids if not source or parts[i].source == source]
        return [replace(p) for p in found[:limit]], len(found), result.approximate and bool(found)
