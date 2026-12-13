"""Pièce proposée par une source, avec son classement, son nom normalisé et ses cotes attendues."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

GENERIC = "GENERIC"


@dataclass
class Candidate:
    source: str                              # libellé de la source
    key: str                                 # identifiant chez la source
    url: str                                 # fichier
    page_url: str
    license: str
    family: str
    subfamily: str
    prefix: str                              # premier élément du nom : ROULEMENT, VIS…
    reference: str
    dimensions: str = ""
    manufacturer: str = ""
    format: str = "STEP"
    title: str = ""                          # nom d'origine chez la source
    size: int = 0
    sha256: str = ""
    git_sha: str = ""                        # empreinte Git quand la source est un dépôt
    material: str = ""
    note: str = ""
    expected: list[tuple] = field(default_factory=list)   # voir verify.py
    keywords: str = ""
    member: str = ""                         # fichier à extraire quand la source publie une archive ZIP
    recipe: dict = field(default_factory=dict)   # pièce construite sur place : forme et cotes (shapes.py), aucun téléchargement
    rejected: str = ""                       # motif : le modèle porte cette référence mais n'est pas utilisable

    @property
    def filename(self) -> str:
        parts = (self.prefix, self.reference, self.dimensions, self.manufacturer or GENERIC)
        return "_".join(p for p in map(slug, parts) if p) + "_GENERE" * bool(self.recipe) + f".{self.format.lower()}"


def slug(text: str) -> str:
    """Élément de nom de fichier : lettres, chiffres, « - », « _ » et « . », sans accents."""
    text = unicodedata.normalize("NFKD", text.replace("×", "x").replace("ø", "D").replace("Ø", "D"))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"-{2,}", "-", re.sub(r"[^A-Za-z0-9.\-_]+", "-", text)).strip("-._")


def mm(value) -> str:
    return f"{float(value):g}"
