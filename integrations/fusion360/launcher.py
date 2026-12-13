"""Détection de Fusion 360 et ouverture de fichiers."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path


class FusionNotFound(RuntimeError):
    pass


def find_fusion(override: str = "") -> Path | None:
    """Exécutable Fusion360.exe : réglage manuel, association .f3d, puis dossier d'installation."""
    if override and Path(override).is_file():
        return Path(override)
    candidates = []
    if registered := _registered_command():
        candidates.append(registered)
    root = Path(os.environ.get("LOCALAPPDATA", "")) / "Autodesk" / "webdeploy" / "production"
    if root.is_dir():
        candidates += sorted(root.glob("*/Fusion360.exe"), key=lambda p: p.stat().st_mtime, reverse=True)
    return next((p for p in candidates if p.is_file()), None)


def _registered_command() -> Path | None:
    import winreg
    try:
        prog_id = winreg.QueryValue(winreg.HKEY_CLASSES_ROOT, ".f3d")
        command = winreg.QueryValue(winreg.HKEY_CLASSES_ROOT, rf"{prog_id}\shell\open\command")
    except OSError:
        return None
    executable = command.split('"')[1] if command.startswith('"') else command.split(" ")[0]
    return Path(executable) if executable.lower().endswith("fusion360.exe") else None


def is_running() -> bool:
    result = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Fusion360.exe", "/NH"], capture_output=True,
                            text=True, errors="replace", creationflags=subprocess.CREATE_NO_WINDOW)
    return "fusion360.exe" in result.stdout.lower()


def open_in_fusion(path: Path, override: str = "") -> None:
    if not path.is_file():
        raise FileNotFoundError(f"Fichier introuvable : {path}")
    executable = find_fusion(override)
    if not executable:
        raise FusionNotFound("Fusion 360 n'a pas été trouvé. Indique son emplacement dans les paramètres.")
    subprocess.Popen([str(executable), str(path)], close_fds=True)


def reveal(path: Path) -> None:
    """Ouvre l'Explorateur avec le fichier sélectionné."""
    if path.exists():
        subprocess.Popen(f'explorer /select,"{path}"')
    elif path.parent.is_dir():
        os.startfile(path.parent)
    else:
        raise FileNotFoundError(f"Dossier introuvable : {path.parent}")
