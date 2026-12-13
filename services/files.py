"""Opérations disque sûres : copie vérifiée, noms uniques, corbeille."""
from __future__ import annotations

import hashlib
import os
import re
import shutil
from collections.abc import Iterator
from pathlib import Path

from models.component import SUPPORTED_FORMATS
from services.context import JobContext

_CHUNK = 4 * 1024 * 1024
_RESERVED = {"con", "prn", "aux", "nul", *(f"{p}{i}" for p in ("com", "lpt") for i in range(1, 10))}


def sha256(path: Path, ctx: JobContext | None = None) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(_CHUNK):
            if ctx:
                ctx.check()
            digest.update(chunk)
    return digest.hexdigest()


def safe_name(name: str) -> str:
    """Nom valide sous Windows, accents conservés."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    if not name:
        raise ValueError("Nom vide ou invalide")
    return f"_{name}" if name.split(".")[0].lower() in _RESERVED else name[:180]


def unique_path(path: Path) -> Path:
    """Chemin libre : « pièce.step », « pièce (2).step »… Rien n'est jamais écrasé."""
    candidate, index = path, 2
    while candidate.exists():
        candidate = path.with_name(f"{path.stem} ({index}){path.suffix}")
        index += 1
    return candidate


def copy_verified(source: Path, folder: Path, expected_hash: str, name: str = "") -> Path:
    """Copie puis relit la copie avant de lui donner son nom définitif."""
    folder.mkdir(parents=True, exist_ok=True)
    target = unique_path(folder / safe_name(name or source.name))
    partial = target.with_name(target.name + ".partiel")
    try:
        shutil.copy2(source, partial)
        if sha256(partial) != expected_hash:
            raise OSError(f"Copie altérée : {source.name}")
        os.rename(partial, target)           # échoue si la cible existe : pas d'écrasement
    finally:
        partial.unlink(missing_ok=True)
    return target


def move_file(source: Path, target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    if os.path.normcase(source) == os.path.normcase(target):
        os.rename(source, target)            # simple changement de casse
        return target
    target = unique_path(target)
    shutil.move(source, target)
    return target


def to_trash(path: Path) -> None:
    from PySide6.QtCore import QFile
    result = QFile.moveToTrash(str(path))
    if not (result[0] if isinstance(result, tuple) else result):
        raise OSError(f"Mise à la corbeille impossible : {path}")


def walk_cad_files(root: Path, ctx: JobContext | None = None, skip: tuple[Path, ...] = ()) -> Iterator[Path]:
    skipped = {os.path.normcase(p) for p in skip}
    for folder, subfolders, names in os.walk(root):
        if ctx:
            ctx.check()
        subfolders[:] = [d for d in subfolders if not d.startswith(".")
                         and os.path.normcase(os.path.join(folder, d)) not in skipped]
        for name in names:
            if os.path.splitext(name)[1].lower() in SUPPORTED_FORMATS:
                yield Path(folder, name)
