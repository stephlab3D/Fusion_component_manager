from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

SUPPORTED_FORMATS = {".step", ".stp", ".f3d", ".stl", ".iges", ".igs", ".3mf"}
FORMAT_LABELS = {".step": "STEP", ".stp": "STEP", ".f3d": "F3D", ".stl": "STL",
                 ".iges": "IGES", ".igs": "IGES", ".3mf": "3MF"}

STATUS_OK, STATUS_MISSING = "ok", "missing"
PREVIEW_PENDING, PREVIEW_READY, PREVIEW_FAILED = 0, 1, 2


@dataclass
class Category:
    id: int
    folder: str
    label: str
    domain: str
    count: int = 0


@dataclass
class Component:
    name: str
    path: str
    format: str
    category_id: int
    id: int = 0
    uid: str = ""
    reference: str = ""
    manufacturer: str = ""
    subcategory: str = ""
    description: str = ""
    dimensions: str = ""
    dim_x: float | None = None
    dim_y: float | None = None
    dim_z: float | None = None
    diameter: float | None = None
    length: float | None = None
    linked: int = 0                          # 1 : fichier indexé sur place, jamais déplacé
    size: int = 0
    mtime: float = 0.0
    sha256: str = ""
    source: str = ""
    url: str = ""
    license: str = ""
    imported_at: str = ""
    thumbnail: str = ""
    preview_state: int = PREVIEW_PENDING
    preview_error: str = ""
    keywords: str = ""
    status: str = STATUS_OK
    category_label: str = field(default="", compare=False)
    domain: str = field(default="", compare=False)

    @property
    def file(self) -> Path:
        return Path(self.path)

    @property
    def extension(self) -> str:
        return self.file.suffix.lower()
