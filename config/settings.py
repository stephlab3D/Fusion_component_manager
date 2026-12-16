"""Préférences utilisateur persistées en JSON."""
from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from config.paths import APP_DIR, CONFIG_FILE, FROZEN, LIBRARY_NAME

log = logging.getLogger(__name__)


def _default_library() -> str:
    base = APP_DIR if FROZEN else APP_DIR.parent
    return str(base / LIBRARY_NAME)


@dataclass
class Settings:
    library_root: str = field(default_factory=_default_library)
    watched_folders: list[str] = field(default_factory=list)
    scan_on_start: bool = True
    auto_thumbnails: bool = True
    workers: int = field(default_factory=lambda: max(1, min(8, (os.cpu_count() or 4) // 3)))
    conversion_timeout: int = 300
    cache_limit_mb: int = 2048
    backup_keep: int = 15
    fusion_path: str = ""                    # vide : détection automatique
    window_geometry: str = ""
    check_updates: bool = True
    update_source: str = ""                  # vide : adresse livrée avec le programme

    @classmethod
    def load(cls, path: Path = CONFIG_FILE) -> "Settings":
        if not path.exists():
            return cls()
        try:
            raw = json.loads(path.read_text("utf-8"))
        except (OSError, ValueError):
            log.exception("Configuration illisible, valeurs par défaut utilisées")
            path.replace(path.with_suffix(".invalide.json"))
            return cls()
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in raw.items() if k in known})

    def save(self, path: Path = CONFIG_FILE) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), "utf-8")
        tmp.replace(path)
