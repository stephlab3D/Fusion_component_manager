"""Mises à jour du programme : recherche, récupération, contrôle, puis remplacement avec retour en arrière.

Une livraison est un dossier (disque, clé USB, réseau) ou une adresse https qui contient `version.json` et le ZIP
fabriqué par installer/build.py. Le programme en cours ne peut pas se remplacer lui-même : la nouvelle version,
extraite à côté, attend sa fermeture puis prend sa place. `config`, `logs` et la bibliothèque ne sont jamais touchés.
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.parse import urljoin

from config.paths import APP_DIR
from config.version import VERSION
from online.http import open_url, read
from services.context import JobContext

log = logging.getLogger(__name__)

MANIFEST = "version.json"
EXECUTABLE = "FusionComponentManager.exe"
PROGRAM = "Programme"                        # dossier du programme dans le ZIP
PARTS = ("_internal", EXECUTABLE)            # seuls éléments remplacés, le dossier d'abord
WORK_DIR = APP_DIR / "mise_a_jour"
RESULT = "resultat.json"
MAX_SIZE = 4 * 1024 ** 3
_CHUNK = 1024 * 1024


class UpdateError(RuntimeError):
    """Mise à jour refusée ou impossible, avec un message lisible."""


@dataclass(frozen=True)
class Release:
    version: str
    file: str
    sha256: str
    size: int
    notes: str
    source: str


def number(version: str) -> tuple[int, ...]:
    if not re.fullmatch(r"\d+(\.\d+){1,3}", version):
        raise UpdateError(f"Numéro de version illisible : {version[:40]}")
    return tuple(int(part) for part in version.split("."))


def _is_web(source: str) -> bool:
    return "://" in source


def _manifest_address(source: str) -> str:
    if _is_web(source):
        return source if source.lower().endswith(".json") else urljoin(source.rstrip("/") + "/", MANIFEST)
    return str(Path(source) if source.lower().endswith(".json") else Path(source) / MANIFEST)


def latest(source: str) -> Release:
    """Version publiée à cette adresse, plus récente ou non."""
    address = _manifest_address(source.strip())
    try:
        raw = json.loads(read(address, 1024 * 1024) if _is_web(address) else Path(address).read_bytes())
        release = Release(str(raw["version"]), str(raw["file"]), str(raw["sha256"]).lower(), int(raw["size"]),
                          str(raw.get("notes", "")), address)
    except OSError as exc:
        raise UpdateError(f"Dossier de mise à jour inaccessible : {address}") from exc
    except (ValueError, KeyError, TypeError) as exc:
        raise UpdateError("Le fichier version.json est illisible ou incomplet") from exc
    number(release.version)
    if not re.fullmatch(r"[\w.\-]+\.zip", release.file) or not re.fullmatch(r"[0-9a-f]{64}", release.sha256) \
            or not 0 < release.size <= MAX_SIZE:
        raise UpdateError("Le fichier version.json contient des valeurs incorrectes")
    return release


def is_newer(version: str) -> bool:
    return number(version) > number(VERSION)


def fetch(release: Release, folder: Path, ctx: JobContext) -> Path:
    """Copie ou télécharge le ZIP et compare son empreinte à celle annoncée."""
    folder.mkdir(parents=True, exist_ok=True)
    target, digest, done = folder / release.file, hashlib.sha256(), 0
    try:
        with (open_url(urljoin(release.source, release.file)) if _is_web(release.source)
              else (Path(release.source).parent / release.file).open("rb")) as stream, target.open("wb") as out:
            while block := stream.read(_CHUNK):
                ctx.check()
                done += len(block)
                if done > release.size:
                    break
                digest.update(block)
                out.write(block)
                ctx.progress(done, release.size, f"Version {release.version}")
    except OSError as exc:
        raise UpdateError(f"Récupération impossible : {exc}") from exc
    if done != release.size or digest.hexdigest() != release.sha256:
        target.unlink(missing_ok=True)
        raise UpdateError("Le fichier reçu est incomplet ou modifié : il a été refusé")
    return target


def unpack(archive: Path, folder: Path, ctx: JobContext) -> Path:
    """Extrait le programme ; les noms qui sortiraient du dossier sont refusés."""
    shutil.rmtree(folder, ignore_errors=True)
    try:
        with zipfile.ZipFile(archive) as package:
            members = [m for m in package.infolist() if not m.is_dir() and PurePosixPath(m.filename).parts[:1] == (PROGRAM,)]
            if f"{PROGRAM}/{EXECUTABLE}" not in {m.filename for m in members}:
                raise UpdateError("Ce ZIP n'est pas une livraison de Fusion Component Manager")
            if sum(m.file_size for m in members) > MAX_SIZE:
                raise UpdateError("Archive anormalement volumineuse")
            for index, member in enumerate(members):
                ctx.check()
                parts = PurePosixPath(member.filename).parts[1:]
                if parts[0] not in PARTS or any(p == ".." or ":" in p or "\\" in p for p in parts):
                    raise UpdateError(f"Contenu inattendu dans l'archive : {member.filename}")
                target = folder.joinpath(*parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                with package.open(member) as source, target.open("wb") as out:     # lecture contrôlée par CRC
                    shutil.copyfileobj(source, out, _CHUNK)
                ctx.progress(index + 1, len(members), "Extraction")
    except (zipfile.BadZipFile, OSError, EOFError) as exc:
        raise UpdateError(f"Archive illisible : {exc}") from exc
    return folder


def start_program(executable: Path, *arguments: str) -> subprocess.Popen:
    """Lance un exécutable PyInstaller sans lui transmettre l'environnement de celui-ci."""
    environment = {k: v for k, v in os.environ.items() if not k.startswith("_PYI")}
    environment["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return subprocess.Popen([str(executable), *arguments], env=environment, cwd=executable.parent.parent, close_fds=True)


def self_test(program: Path, timeout: int = 180) -> str:
    """Fait travailler le programme extrait avant de lui confier l'installation ; renvoie sa version."""
    answer = program.parent / "essai.json"
    answer.unlink(missing_ok=True)
    process = start_program(program / EXECUTABLE, "--verifier", str(answer))
    try:
        process.wait(timeout)
        result = json.loads(answer.read_text("utf-8"))
    except subprocess.TimeoutExpired as exc:
        process.kill()
        raise UpdateError("La nouvelle version ne répond pas : rien n'a été changé") from exc
    except (OSError, ValueError) as exc:
        raise UpdateError("La nouvelle version ne démarre pas sur ce PC : rien n'a été changé") from exc
    if not result["ok"]:
        raise UpdateError(f"La nouvelle version a échoué à son essai, rien n'a été changé : {result['error']}")
    return result["version"]


def prepare(archive: Path, ctx: JobContext, work: Path = WORK_DIR) -> tuple[Path, str]:
    """Programme extrait, essayé et plus récent que celui-ci."""
    program = unpack(archive, work / "nouveau", ctx)
    ctx.progress(0, 0, "Essai de la nouvelle version")
    version = self_test(program)
    if not is_newer(version):
        raise UpdateError(f"Ce ZIP contient la version {version}, tu as déjà la {VERSION}")
    return program, version


def _rename(source: Path, target: Path, deadline: float) -> None:
    """Windows refuse tant qu'un fichier est utilisé : on réessaie jusqu'à l'échéance."""
    while True:
        try:
            source.rename(target)
            return
        except OSError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.5)


def replace_program(source: Path, target: Path, wait: float = 60, ctx: JobContext | None = None) -> None:
    """Met les fichiers de `source` à la place de ceux de `target`. En cas d'échec, l'ancien programme est remis."""
    ctx = ctx or JobContext()
    target.mkdir(parents=True, exist_ok=True)
    fresh, old = target / "mise_a_jour" / "copie", target / "mise_a_jour" / "ancien"
    for folder in (fresh, old):
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
    files = [f for name in PARTS for f in ([source / name] if (source / name).is_file() else (source / name).rglob("*"))
             if f.is_file()]
    for index, file in enumerate(files):     # copie longue faite avant de toucher au programme en place
        copy = fresh / file.relative_to(source)
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(file, copy)
        ctx.progress(index + 1, len(files), "Copie du programme")
    moved, placed, deadline = [], [], time.monotonic() + wait
    try:
        for name in PARTS:
            if (target / name).exists():
                _rename(target / name, old / name, deadline)
                moved.append(name)
        for name in PARTS:
            _rename(fresh / name, target / name, deadline + 5)
            placed.append(name)
    except OSError as exc:
        for name in placed:
            _rename(target / name, fresh / name, time.monotonic() + 10)
        for name in moved:
            _rename(old / name, target / name, time.monotonic() + 10)
        raise UpdateError("Le programme est encore utilisé : ferme Fusion Component Manager puis recommence") from exc


def _wait_for(process_id: int, seconds: int = 120) -> None:
    kernel = ctypes.windll.kernel32
    kernel.OpenProcess.restype = ctypes.c_void_p
    handle = kernel.OpenProcess(0x00100000, False, process_id)     # SYNCHRONIZE
    if handle:
        kernel.WaitForSingleObject(ctypes.c_void_p(handle), seconds * 1000)
        kernel.CloseHandle(ctypes.c_void_p(handle))


def launch_replacement(program: Path, target: Path = APP_DIR) -> None:
    """Dernière action de l'ancienne version, juste avant de se fermer."""
    start_program(program / EXECUTABLE, "--remplacer", str(target), str(os.getpid()))


def run_replacement(target: Path, process_id: int) -> None:
    """Exécuté par la nouvelle version, depuis son dossier d'extraction."""
    result = {"ok": True, "version": VERSION, "error": ""}
    try:
        _wait_for(process_id)
        replace_program(APP_DIR, target)
    except (UpdateError, OSError) as exc:
        log.exception("Mise à jour impossible")
        result.update(ok=False, error=str(exc))
    (target / "mise_a_jour" / RESULT).write_text(json.dumps(result, ensure_ascii=False), "utf-8")
    start_program(target / EXECUTABLE)


def finish(work: Path = WORK_DIR) -> dict | None:
    """Au démarrage suivant : résultat de la mise à jour, puis nettoyage du dossier de travail."""
    if not work.is_dir():
        return None
    result = None
    try:
        result = json.loads((work / RESULT).read_text("utf-8"))
    except (OSError, ValueError):
        pass
    for _ in range(40):                      # le programme qui a fait l'échange met un instant à se fermer
        shutil.rmtree(work, ignore_errors=True)
        if not work.exists():
            break
        time.sleep(0.5)
    return result


def run_self_test(answer: Path) -> None:
    """Essai réel : interface, 3D, puis construction et relecture d'une pièce par un processus de conversion."""
    result = {"ok": False, "version": VERSION, "error": ""}
    try:
        import tempfile
        import threading

        import vtkmodules.vtkRenderingOpenGL2  # noqa: F401
        from PySide6 import QtWidgets  # noqa: F401

        from services.conversion import ConversionPool
        recipe = {"forme": "washer", "nom": "ESSAI", "d": 5.3, "D": 10.0, "h": 1.0}
        with tempfile.TemporaryDirectory() as folder:
            part, image = Path(folder) / "essai.step", Path(folder) / "essai.png"
            pool = ConversionPool(1, 60)
            try:
                for options in ({"build": recipe}, {"png": image}):
                    done, output = threading.Event(), {}
                    pool.submit(part, **options, callback=lambda _, r, d=done, o=output: (o.update(r), d.set()))
                    if not done.wait(70) or not output.get("ok"):
                        raise RuntimeError(output.get("error") or "conversion sans réponse")
            finally:
                pool.close()
            if output["image"] and not image.is_file():
                raise RuntimeError("aperçu 3D absent")
        result["ok"] = True
    except Exception as exc:                 # tout échec doit être rapporté à la version en place
        result["error"] = f"{type(exc).__name__} : {exc}"
    answer.write_text(json.dumps(result, ensure_ascii=False), "utf-8")


def command_line(arguments: list[str]) -> bool:
    """Commandes internes de l'exécutable ; faux si l'application doit s'ouvrir normalement."""
    if len(arguments) == 2 and arguments[0] == "--verifier":
        run_self_test(Path(arguments[1]))
    elif len(arguments) == 3 and arguments[0] == "--remplacer":
        run_replacement(Path(arguments[1]), int(arguments[2]))
    else:
        return False
    return True


if __name__ == "__main__":
    command_line(sys.argv[1:])
