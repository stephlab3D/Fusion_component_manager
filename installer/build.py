"""Construit l'exécutable Windows dans dist/FusionComponentManager.

python installer/build.py

Les préférences et le journal d'une version déjà installée au même endroit sont conservés.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from config.version import VERSION  # noqa: E402

NAME = "FusionComponentManager"
BUILD, TARGET = ROOT / "build", ROOT / "dist" / NAME
KEPT = {"config", "logs"}                    # données de l'utilisateur, jamais effacées


def make_icon(target: Path) -> None:
    """Icône Windows tirée de l'icône vectorielle de l'application."""
    import struct

    from PySide6.QtCore import QBuffer, QByteArray, QSize
    from PySide6.QtGui import QGuiApplication, QIcon
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    application = QGuiApplication.instance() or QGuiApplication([])
    icon, images = QIcon(str(ROOT / "assets/icons/app.svg")), []
    for size in (16, 24, 32, 48, 64, 128, 256):
        data = QByteArray()
        buffer = QBuffer(data)
        buffer.open(QBuffer.WriteOnly)
        icon.pixmap(QSize(size, size), 1.0).save(buffer, "PNG")
        images.append((size, bytes(data)))
    del application
    offset, entries = 6 + 16 * len(images), b""
    for size, data in images:
        entries += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    target.write_bytes(struct.pack("<HHH", 0, 1, len(images)) + entries + b"".join(d for _, d in images))


def make_version(target: Path) -> None:
    numbers = tuple(int(n) for n in VERSION.split(".")) + (0,)
    strings = {"FileDescription": "Fusion Component Manager", "ProductName": "Fusion Component Manager",
               "FileVersion": VERSION, "ProductVersion": VERSION, "OriginalFilename": f"{NAME}.exe"}
    rows = ", ".join(f"StringStruct({k!r}, {v!r})" for k, v in strings.items())
    target.write_text(f"VSVersionInfo(ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}), kids=["
                      f"StringFileInfo([StringTable('040C04B0', [{rows}])]), "
                      "VarFileInfo([VarStruct('Translation', [0x040C, 1200])])])", "utf-8")


def publish(built: Path) -> None:
    """Remplace le programme sans toucher aux préférences."""
    executable = TARGET / f"{NAME}.exe"
    if executable.exists():
        try:
            executable.rename(executable)    # refusé par Windows si l'application est ouverte
            with executable.open("ab"):
                pass
        except OSError:
            sys.exit("L'application est ouverte : ferme-la puis relance la construction.")
    TARGET.mkdir(parents=True, exist_ok=True)
    for old in TARGET.iterdir():
        if old.name not in KEPT:
            shutil.rmtree(old) if old.is_dir() else old.unlink()
    for new in built.iterdir():
        shutil.move(new, TARGET / new.name)
    settings = TARGET / "config" / "settings.json"
    if not settings.exists() and (ROOT / "config/settings.json").exists():
        settings.parent.mkdir(exist_ok=True)
        shutil.copy2(ROOT / "config/settings.json", settings)


def main() -> None:
    BUILD.mkdir(exist_ok=True)
    make_icon(BUILD / "app.ico")
    make_version(BUILD / "version.txt")
    subprocess.run([sys.executable, "-m", "PyInstaller", str(ROOT / "installer/fcm.spec"), "--noconfirm", "--clean",
                    "--log-level", "WARN", "--distpath", str(BUILD / "dist"), "--workpath", str(BUILD / "work")],
                   check=True, cwd=ROOT)
    publish(BUILD / "dist" / NAME)
    size = sum(f.stat().st_size for f in TARGET.rglob("*") if f.is_file())
    print(f"{TARGET / NAME}.exe, {size / 1024 ** 2:.0f} Mo")


if __name__ == "__main__":
    main()
