"""Fichiers CAO récupérés avec le navigateur, à proposer au classement."""
from __future__ import annotations

import shutil
import time
import uuid
import zipfile
from pathlib import Path, PurePosixPath

from models.component import SUPPORTED_FORMATS
from services import files

_PREFIX = "extrait-"
_MAX_EXTRACTED = 4 * 1024 ** 3


def recent(folder: Path, days: int = 7) -> list[Path]:
    """Fichiers CAO et archives ZIP récents, du plus récent au plus ancien."""
    found = []
    try:
        for path in folder.iterdir():
            if path.suffix.lower() in SUPPORTED_FORMATS | {".zip"} and path.is_file():
                modified = path.stat().st_mtime
                if time.time() - modified < days * 86400 and (path.suffix.lower() != ".zip" or cad_members(path)):
                    found.append((modified, path))
    except OSError:
        return []
    return [p for _, p in sorted(found, reverse=True)]


def cad_members(archive: Path) -> list[zipfile.ZipInfo]:
    try:
        with zipfile.ZipFile(archive) as content:
            return [i for i in content.infolist() if not i.is_dir()
                    and PurePosixPath(i.filename).suffix.lower() in SUPPORTED_FORMATS]
    except (OSError, zipfile.BadZipFile):
        return []


def extract(archive: Path, destination: Path) -> list[Path]:
    """Extrait uniquement les fichiers CAO, à plat, dans un nouveau dossier. L'archive n'est pas modifiée."""
    members = cad_members(archive)
    if sum(m.file_size for m in members) > _MAX_EXTRACTED:
        raise OSError("Archive trop volumineuse une fois décompressée")
    folder = destination / f"{_PREFIX}{uuid.uuid4().hex}"
    folder.mkdir(parents=True)
    result = []
    with zipfile.ZipFile(archive) as content:
        for member in members:
            # Seul le nom est repris : un chemin piégé (« ../ ») ne peut pas sortir du dossier.
            target = files.unique_path(folder / files.safe_name(PurePosixPath(member.filename.replace("\\", "/")).name))
            with content.open(member) as source, target.open("wb") as output:
                while chunk := source.read(1024 * 1024):
                    output.write(chunk)
            result.append(target)
    return result


def remove_extracted(destination: Path) -> None:
    """Efface les copies extraites lors des sessions précédentes."""
    for folder in destination.glob(f"{_PREFIX}*"):
        if folder.is_dir():
            shutil.rmtree(folder, ignore_errors=True)
