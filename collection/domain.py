"""Une collection : son dossier, ses familles, ses étapes de collecte et ses références prioritaires.

Les collections partagent la base, la recherche et les outils de l'application ; seule cette description change.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Wanted:
    """Référence demandée en priorité ; `pattern` la reconnaît dans « référence dimensions »."""
    family: str
    subfamily: str                           # vide : toute la famille
    reference: str
    pattern: str
    size: str = ""
    page: str = ""                           # fiche du fabricant, si elle est connue
    maker: str = ""

    def matches(self, family: str, subfamily: str, text: str) -> bool:
        return family == self.family and self.subfamily in ("", subfamily) and bool(re.search(self.pattern, text, re.I))


@dataclass(frozen=True, eq=False)
class Domain:
    key: str
    label: str                               # « Collection mécanique »
    title: str                               # « Rapport de la collection mécanique »
    root_name: str                           # dossier, à la racine de la bibliothèque
    report: str                              # nom du rapport HTML
    families: dict[str, tuple[str, str, tuple[str, ...]]]   # dossier -> (libellé, catégorie, sous-dossiers)
    steps: tuple[tuple[str, tuple[str, ...]], ...]
    wanted: tuple[Wanted, ...]
    links: tuple[str, ...]                   # sites proposés pour une référence indisponible (online.sources.SITES)
    volume: str                              # taille de la première collecte, annoncée avant de la lancer
    extra_folders: dict[str, tuple[str, ...]] = field(default_factory=dict)   # ajoutés à l'arborescence demandée
    notes: tuple[str, ...] = ()              # « À savoir » du rapport

    def subfolders(self, family: str) -> tuple[str, ...]:
        return self.families[family][2] + self.extra_folders.get(family, ())

    def category(self, family: str) -> str:
        return self.families[family][1]


def sub_label(folder: str) -> str:
    return folder.replace("_", " ").replace("minatures", "miniatures")
