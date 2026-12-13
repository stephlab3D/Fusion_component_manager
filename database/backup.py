"""Sauvegarde et restauration de la base par l'API de copie en ligne de SQLite."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path


def backup(source: Path, folder: Path, keep: int = 15, tag: str = "auto") -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"library_{datetime.now():%Y%m%d_%H%M%S_%f}_{tag}.db"
    tmp = target.with_suffix(".tmp")
    with closing(sqlite3.connect(source)) as src, closing(sqlite3.connect(tmp)) as dst:
        src.backup(dst)
        dst.execute("PRAGMA journal_mode = DELETE")
    verify(tmp)
    tmp.replace(target)
    # Seules les sauvegardes automatiques sont purgées ; les manuelles restent.
    for old in sorted(folder.glob("library_*_auto.db"), reverse=True)[keep:]:
        old.unlink()
    return target


def verify(path: Path) -> int:
    """Contrôle l'intégrité et retourne le nombre de composants."""
    with closing(sqlite3.connect(path)) as con:
        if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise sqlite3.DatabaseError(f"Base corrompue : {path.name}")
        return con.execute("SELECT COUNT(*) FROM components").fetchone()[0]


def list_backups(folder: Path) -> list[Path]:
    return sorted(folder.glob("library_*.db"), reverse=True)


def restore(source: Path, database: Path, folder: Path) -> None:
    """Remplace la base après avoir sauvegardé l'état courant. Connexions fermées au préalable."""
    verify(source)
    if database.exists():
        backup(database, folder, tag="avant-restauration")
    with closing(sqlite3.connect(source)) as src, closing(sqlite3.connect(database)) as dst:
        src.backup(dst)
