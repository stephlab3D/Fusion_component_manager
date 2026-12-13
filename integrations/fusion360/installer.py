"""Installation du module complémentaire dans Fusion 360.

En ligne de commande : python -m integrations.fusion360.installer install|uninstall|status
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
from pathlib import Path

from config.paths import RESOURCE_DIR

NAME = "FusionComponentLibrary"
SOURCE = RESOURCE_DIR / "integrations" / "fusion360" / "addin" / NAME
# Moteur partagé avec l'application, recopié dans `core/` avec des imports relatifs.
_SHARED = {"models/component.py": "component.py", "services/search.py": "search.py", "services/text.py": "text.py"}


def addins_folder() -> Path:
    return Path(os.environ["APPDATA"]) / "Autodesk" / "Autodesk Fusion 360" / "API" / "AddIns"


def _version(folder: Path) -> str:
    try:
        return json.loads((folder / f"{NAME}.manifest").read_text("utf-8"))["version"]
    except (OSError, ValueError, KeyError):
        return ""


def build(target: Path, library_root: Path) -> None:
    """Assemble un module complet et autonome dans `target`."""
    shutil.copytree(SOURCE, target, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
    core = target / "core"
    core.mkdir(exist_ok=True)
    (core / "__init__.py").touch()
    for source, name in _SHARED.items():
        text = (RESOURCE_DIR / source).read_text("utf-8")
        (core / name).write_text(re.sub(r"^from (?:models|services)\.(\w+) import", r"from .\1 import", text, flags=re.M), "utf-8")
    (target / "config.json").write_text(json.dumps({"library_root": str(library_root)}, ensure_ascii=False), "utf-8")


def status(library_root: Path) -> str:
    """absent, obsolete ou installed."""
    target = addins_folder() / NAME
    if not target.is_dir():
        return "absent"
    try:
        configured = json.loads((target / "config.json").read_text("utf-8"))["library_root"]
    except (OSError, ValueError, KeyError):
        return "obsolete"
    current = _version(target) == _version(SOURCE) and os.path.normcase(configured) == os.path.normcase(library_root)
    return "installed" if current else "obsolete"


def install(library_root: Path) -> Path:
    if not addins_folder().is_dir():
        raise FileNotFoundError("Dossier des modules Fusion 360 introuvable : lance Fusion au moins une fois.")
    target = addins_folder() / NAME
    build(target, library_root)
    return target


def uninstall() -> None:
    """Ne supprime que notre module, reconnu à son manifeste."""
    target = addins_folder() / NAME
    if target.is_dir() and _version(target):
        shutil.rmtree(target)


if __name__ == "__main__":
    from config.settings import Settings
    root = Path(Settings.load().library_root)
    command = sys.argv[1] if len(sys.argv) > 1 else "status"
    if command == "install":
        print(install(root))
    elif command == "uninstall":
        uninstall()
    print(status(root))
